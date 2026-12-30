"""Advance tax: the four instalments of a financial year, the cumulative amount due by each from the year's total tax
estimate, less the TDS and advance tax the user has paid, and the interest the law adds when an instalment is short.

The rules (Income-tax Act 1961, sections 207 to 211, 234B and 234C; from tax year 2026-27 the Income-tax Act 2025,
section 404 for who pays and sections 424 and 425 for the interest):
- Advance tax is due when the year's tax less TDS is ₹10,000 or more.
- 15% of it by 15 June, 45% by 15 September, 75% by 15 December and all of it by 15 March, cumulative.
- Capital gains and dividends that arise after a due date can't be foreseen, so the tax on them goes into the
  instalments still to come (by 31 March when none is left) without interest: each instalment here is worked out on
  the income that had arisen by its date.
- Section 234C: 1% a month on each instalment's shortfall (in whole ₹100), for 3 months on the first three and 1 month
  on the last; none for June when 12% was paid by then, none for September when 36% was.
- Section 234B: when advance tax paid by 31 March is less than 90% of the tax, 1% a month on the shortfall from
  1 April until it is paid (a part month counts as a month); a self-assessment payment stops it on the amount paid
  (section 234B(2)).

The TDS and payments the user enters are stored per user (advtax:<uid>) with their choice of reminders, seen only
by them and deleted with the tax data. Arithmetic on the user's own figures; never a view on what to do."""
import json
import math
import re
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import alerts, db, job_status, leader, return_duty, run_marks, tax_due, tax_total
from .config import settings
from .tax_lots import fy_label, money
from .tax_total import round10

KEY = "advtax:"                   # advtax:<uid> = {"remind": bool, "years": {"2026": {"tds", "lines": [TDS/TCS], "paid": [{d, amount, kind}]}}}
RUN_KEY = "moneyjob:advtax:"      # moneyjob:advtax:<due date>:<days before> = when it ran
THRESHOLD = 10000.0
INSTALMENTS = ((6, 15, 0.15), (9, 15, 0.45), (12, 15, 0.75), (3, 15, 1.0))
TOLERANCE = {0: 0.12, 1: 0.36}    # paid at least this share by June and September: no 234C interest for that one
RATE = 0.01                       # a month, for 234B and 234C
MONTHS_234C = (3, 3, 3, 1)
# 234B is shown as if the rest is paid with the return, by its due date: the one table of the Act's dates and the CBDT's
# extensions (tax_due.py), so an audit case's FY 2025-26 date is 21 November 2026, not 31 October (DH-001, R29B-015)
FEE_234F, FEE_234F_SMALL = 5000.0, 1000.0      # a return after its due date; ₹1,000 when total income is ₹5 lakh or less
MAX_AMOUNT = 1e11
MAX_PAYMENTS = 40                 # advance and self-assessment tax payments a year (tax106: was 24, with no kinds)
REMIND_DAYS = (7, 1)
VISITORS_PER_DAY = 150            # remind145: visitors' reminders in one pass, half the email service's free 300 a day
REMIND_AT = ("Asia/Kolkata", "09:00")
ASSUMPTIONS = [
    "The tax is the total tax estimate for the year from your tax report: share gains, intraday, F&O and the other "
    "income and dividends included there, at the rates of your chosen regime.",
    "A resident individual under 60 is assumed. A resident aged 60 or more with no business income doesn't pay advance "
    "tax (section 207).",
    "Each instalment is worked out on the share gains and dividends that had arisen by its due date; everything else "
    "(salary, interest, intraday and F&O results) is counted for the whole year at every date.",
    "Interest is shown on whole ₹100 of shortfall, the way rule 119A rounds it.",
    "Payments dated after 31 March are self-assessment tax. Section 234B interest runs to each one on the shortfall then "
    "outstanding, and after it only on what is left (section 234B(2)). On an amount still unpaid it is counted to the "
    "return's due date, or to today once that date has passed. The due date is 31 July, 31 August with intraday or F&O "
    "income from FY 2025-26 (Finance Act 2026), or 31 October when a tax audit applies, as extended by the CBDT: for FY "
    "2025-26 audit cases, 21 November 2026 (Circular 7/2026).",
    "Section 234A (a return filed after its due date): 1% a month or part of a month, from the day after the due date, "
    "on the tax still unpaid then. It is counted only once the due date has passed, as if the return is filed today, and "
    "with it the section 234F fee (₹5,000, or ₹1,000 when total income is ₹5 lakh or less).",
    "Section 234C: tax on gains and dividends that arose after 15 March carries no interest for March when paid by "
    "31 March (first proviso to section 234C).",
]


def due_dates(fy: int) -> list[dict]:
    """The year's four due dates, with the cumulative share of the tax due by each."""
    out = []
    for i, (m, d, pct) in enumerate(INSTALMENTS):
        day = date(fy if m >= 4 else fy + 1, m, d)
        out.append({"n": i, "date": day.isoformat(), "pct": pct, "label": day.strftime("%-d %b %Y")})
    return out


def floor100(v: float) -> float:
    return math.floor(max(0.0, v) / 100) * 100


def paid_by(payments: list[dict], day: str) -> float:
    return round(sum(p["amount"] for p in payments if p["d"] <= day), 2)


def months_234b(fy: int, pay_day: date) -> int:
    """Months from 1 April after the year to the month of payment, a part month counting as a month."""
    return max(0, (pay_day.year - (fy + 1)) * 12 + pay_day.month - 3)


def return_due(fy: int, business: bool = False, audit: bool = False) -> date:
    """The return's due date: 31 October when a tax audit applies, else 31 July, or 31 August with business income
    (intraday, F&O) from FY 2025-26, each as the CBDT extended it (tax_due.py)."""
    return tax_due.return_due(fy, business, audit)


def is_advance(fy: int, p: dict) -> bool:
    """A payment counts as advance tax when it is dated by 31 March of the year and wasn't entered as self-assessment
    tax: advance tax can't be paid after the year ends, so one marked advance but dated later counts as self-assessment
    tax (the steps say so). A payment entered before kinds were kept goes by its date alone."""
    return p["d"] <= f"{fy + 1}-03-31" and p.get("kind") != "self"


def split_paid(fy: int, payments: list[dict]) -> tuple[list[dict], list[dict]]:
    """(advance tax, self-assessment tax): payments dated by 31 March of the year are advance tax, later ones
    self-assessment tax (section 140A), and one entered as self-assessment tax is that whatever its date (tax106). The
    ITR export splits them the same way."""
    return [p for p in payments if is_advance(fy, p)], [p for p in payments if not is_advance(fy, p)]


def month_no(fy: int, day: date) -> int:
    """The month of `day` counted from April after the year (April = 1)."""
    return (day.year - (fy + 1)) * 12 + day.month - 3


def interest_234b(fy: int, short: float, later: list[dict], today: date, return_by: date) -> dict:
    """Section 234B month by month: 1% a month or part of a month on the shortfall from 1 April after the year. On a
    self-assessment payment the interest runs to it on the shortfall then outstanding, and after it only on what is
    left (section 234B(2)). Fully paid: it stops at the month of the last payment needed. Still unpaid: it runs to the
    return's due date, or to today once that has passed."""
    left = short
    paid_months: dict[int, float] = {}
    paid_until = None
    for p in sorted(later, key=lambda p: p["d"]):
        if left <= 0.005:
            break
        # month 0: self-assessment tax paid before 1 April (tax106) comes off the shortfall before any interest
        n = max(0, month_no(fy, date.fromisoformat(p["d"])))
        use = min(left, p["amount"])
        paid_months[n] = paid_months.get(n, 0.0) + use
        left = round(left - use, 2)
        paid_until = p["d"]
    unpaid = left > 0.005
    end = max(today, return_by) if unpaid else date.fromisoformat(paid_until) if paid_until else return_by
    last = month_no(fy, end) if unpaid or paid_until else 0
    periods, out, cur = [], round(short - paid_months.get(0, 0.0), 2), 0.0
    for m in range(1 if out > 0.005 else 0, max(0, last) + 1 if out > 0.005 else 0):
        base = floor100(out)
        if periods and periods[-1]["base"] == base:
            periods[-1]["months"] += 1
        elif base > 0:
            periods.append({"base": base, "months": 1})
        cur += base * RATE
        out = round(out - paid_months.get(m, 0.0), 2)        # paid in month m: interest for m on the amount before it
        if out <= 0.005:
            break
    return {"interest": round(cur, 2), "months": sum(x["months"] for x in periods), "periods": periods,
            "until": end.isoformat(), "unpaid": round(max(0.0, left), 2), "fully_paid": not unpaid,
            "self_assessment": round(sum(p["amount"] for p in later), 2), "to_today": unpaid and today > return_by}


def schedule(fy: int, tax: float, tax_upto: list[float], tds: float, payments: list[dict], today: date,
             business: bool = False, audit: bool = False, tcs: float = 0.0, hold_interest: bool = False) -> dict:
    """The year's instalments. `hold_interest` (Release 225): a salary is entered and its TDS isn't, so what is short isn't known yet and no
    interest is worked out until the person says (tds_question). `tax` is the year's total tax; `tax_upto[i]` the same with only the share gains and
    dividends that had arisen by due date i (the last is to 15 March). `tds` is the TDS for the year and `payments`
    the tax paid ({d, amount}): by 31 March advance tax, after it self-assessment tax. `business` is whether the year
    has business income, which moves the return's due date (and so 234B's months) to 31 August. `tcs` is the tax
    collected at source the user entered: like TDS, it comes off the tax before the instalments (section 209(1)(d))."""
    payments = sorted(payments, key=lambda p: p["d"])
    advance, later = split_paid(fy, payments)
    credit = tds + tcs
    net = max(0.0, tax - credit)
    due = net >= THRESHOLD
    today_s = today.isoformat()
    paid_march_end = paid_by(advance, f"{fy + 1}-03-31")
    rows, nxt = [], None
    for dd, upto in zip(due_dates(fy), tax_upto):
        i = dd["n"]
        base = max(0.0, min(net, upto - credit))
        paid = paid_by(advance, dd["date"])
        late = 0.0
        if i == 3:
            # first proviso to section 234C: tax on gains and dividends that arose after 15 March carries no interest
            # when paid by 31 March; whatever of it isn't paid by then counts in the March shortfall
            late = round(net - base, 2)
            late_short = max(0.0, late - max(0.0, paid_march_end - min(paid, base)))
            required = round(net, 2) if due else 0.0
            short = round(max(0.0, base - paid) + late_short, 2) if due else 0.0
        else:
            required = round(dd["pct"] * base, 2) if due else 0.0
            short = round(max(0.0, required - paid), 2)
        passed = today_s > dd["date"]
        tol = TOLERANCE.get(i)
        tolerated = due and short > 0 and tol is not None and paid >= tol * base
        interest = 0.0
        if due and short > 0 and not tolerated and not hold_interest:
            interest = round(floor100(short) * RATE * MONTHS_234C[i], 2)
        status = "passed" if passed else "next" if nxt is None else "later"
        if not passed and nxt is None:
            nxt = i
        rows.append({**dd, "base": round(base, 2), "required": required, "paid": paid, "short": short,
                     "to_pay": short if not passed else 0.0, "interest_234c": interest if passed else 0.0,
                     "interest_if_missed": interest if not passed else 0.0, "months": MONTHS_234C[i],
                     "tolerated": tolerated, "status": status, "late": late,
                     "paid_by_31_march": paid_march_end if i == 3 else None})
    paid_year = paid_march_end
    b_short = round(max(0.0, net - paid_year), 2)
    b_applies = due and paid_year < 0.9 * net and not hold_interest
    rb = return_due(fy, business, audit)
    b = interest_234b(fy, b_short, later, today, rb) if b_applies else None
    b234 = {"applies": b_applies, "paid": paid_year, "ninety_pct": round(0.9 * net, 2), "short": b_short,
            "months": b["months"] if b else 0, "until": b["until"] if b else rb.isoformat(),
            "interest": b["interest"] if b else 0.0, "periods": b["periods"] if b else [],
            "self_assessment": round(sum(p["amount"] for p in later), 2), "unpaid": b["unpaid"] if b else 0.0,
            "fully_paid": b["fully_paid"] if b else True, "to_today": b["to_today"] if b else False,
            "return_by": rb.isoformat()}
    return {"fy": fy, "label": fy_label(fy), "tax": round(tax, 2), "tds": round(tds, 2), "tcs": round(tcs, 2), "net": round(net, 2), "due": due,
            "threshold": THRESHOLD, "instalments": rows, "next": nxt, "paid": paid_year,
            "self_assessment": b234["self_assessment"],
            "interest_234c": round(sum(r["interest_234c"] for r in rows), 2), "b234": b234,
            "interest_held": hold_interest,
            "steps": ([held_step(fy)] if hold_interest else []) + steps(fy, net, due, rows, b234, tcs > 0, [p for p in payments if p.get("kind") == "advance" and not is_advance(fy, p)])}


# Release 225 (P1-8: a ₹24 lakh salary with no TDS typed was billed as ₹3.04 lakh of unpaid advance tax with 234C interest, while /tax takes the
# salary's tax as already cut). An employer has to deduct tax on salary (section 192(1); section 392 of the 2025 Act), and advance tax and both
# interests are worked out on the tax less what is deducted (sections 209(1)(d), 234B(1) and 234C(1)), so the figure waits for that answer.
# https://www.incometaxindia.gov.in/w/section-404-6 and https://www.incometaxindia.gov.in/w/section-425-6
def held_step(fy: int) -> str:
    sec = "section 392 of the Income-tax Act, 2025; 192 before" if fy >= 2026 else "section 192"
    return (f"You entered a salary and no TDS. An employer deducts tax on salary ({sec}), and that comes off first, so these figures still have all "
            "of the salary's tax in them and no interest is worked out until the TDS is entered.")


def tds_question(fy: int, total: dict, tds: float, saved: dict) -> dict | None:
    """{"salary", "tax"}: the salary entered and the tax on it alone, when no TDS is entered and the person hasn't said none was cut; None when
    there is nothing to ask (no salary, no tax on it, TDS entered or the answer given)."""
    if tds > 0 or saved.get("tds_none") or not total.get("available"):
        return None
    salary = (total.get("income") or {}).get("salary") or 0.0
    if salary <= 0:
        return None
    alone = tax_total.estimate(fy, {**(total.get("inputs") or {}), "other": salary, "salary": salary}, [], 0.0, 0.0)
    tax = ((alone.get("rounded") or {}).get("tax") or 0.0) if alone.get("available") else 0.0
    return {"salary": round(salary, 2), "tax": tax} if tax > 0 else None


def interest_234a(fy: int, owed: float, later: list[dict], due_day: date, on: date) -> dict:
    """Section 234A month by month, as if the return is filed on `on`: 1% a month or part of a month from the day
    after the due date, on the tax unpaid then (in whole ₹100, rule 119A); a self-assessment payment after the due date
    stops it on the amount paid from the month after its own."""
    n = tax_due.months_late(due_day, on)
    out, cur, months = owed, 0.0, 0
    paid = {}
    for p in later:
        d = date.fromisoformat(p["d"])
        if d > due_day:
            m = max(1, tax_due.months_late(due_day, d))
            paid[m] = paid.get(m, 0.0) + p["amount"]
    for m in range(1, n + 1):
        base = floor100(out)
        if base <= 0:
            break
        cur += base * RATE
        months += 1
        out = round(out - paid.get(m, 0.0), 2)
    return {"interest": round(cur, 2), "months": months, "late": n > 0}


def payable(fy: int, s: dict, tax: float, income: float, payments: list[dict], today: date,
            business: bool = False, audit: bool = False, exempt: float | None = None, duty: dict | None = None) -> dict | None:
    """DH-003: what a past year still needs, as one figure: the tax as the return rounds it (section 288B), less TDS,
    advance tax and self-assessment tax paid, plus the interest under sections 234A, 234B and 234C and, once the due
    date has passed, the section 234F fee; the whole rounded to ₹10 again. Worked out as if paid, and the return filed,
    by the due date (or today, once that has passed). None for the year still running. `exempt` is the regime's basic
    exemption limit: a year whose total income is within it needs no return (section 139(1)), so it has no section 234F
    fee however late the date is (RC2B-003: ₹1,000 "payable now" on an income of ₹1,20,780). `duty` (Release 225, return_duty.duty): the
    law's other tests (US shares, TDS, turnover), which need a return whatever the income, so the late fee stands then (section 234F: a person
    "required to furnish a return"); a loss to carry forward is a reason to file, not a duty, so it brings no fee."""
    if today <= date(fy + 1, 3, 31):
        return None
    rb = return_due(fy, business, audit)
    on = max(today, rb)
    advance, later = split_paid(fy, payments)
    adv_t, sa_t = sum(p["amount"] for p in advance), sum(p["amount"] for p in later)
    tcs = s.get("tcs") or 0.0
    left = tax - s["tds"] - tcs - adv_t - sa_t
    sa_by_due = sum(p["amount"] for p in later if p["d"] <= rb.isoformat())
    a = interest_234a(fy, max(0.0, tax - s["tds"] - tcs - adv_t - sa_by_due), later, rb, on)
    if s.get("interest_held"):                    # a salary with its TDS not entered: what is unpaid isn't known yet
        a = {**a, "interest": 0.0, "months": 0}
    i234b = s["b234"]["interest"] if s["b234"]["applies"] else 0.0
    if duty is None and exempt is not None:
        duty = return_duty.duty(fy, income, exempt)
    needed = duty is None or duty["answer"] == "yes"
    fee = (FEE_234F if income > 500000 else FEE_234F_SMALL) if a["late"] and needed else 0.0
    # overhaul: tax paid in excess is set against the interest and the late fee, as the return's own sum does (total tax, interest and fee, less what
    # is paid): ₹4,590 too much paid and a ₹5,000 fee leave ₹410 to pay, not ₹5,000 to pay and ₹4,590 to come back. The same sum as standing()
    whole = left + a["interest"] + i234b + s["interest_234c"] + fee
    total = max(0.0, whole)
    lines = [("Tax on total income, rounded to ₹10 (section 288B)", tax), ("Less TDS", -s["tds"])]
    if tcs:
        lines.append(("Less TCS", -tcs))
    lines.append(("Less advance tax paid", -adv_t))
    if sa_t:
        lines.append(("Less self-assessment tax paid", -sa_t))
    lines += [("Interest under section 234A (late return)", a["interest"]), ("Interest under section 234B", i234b),
              ("Interest under section 234C", s["interest_234c"])]
    if fee:
        lines.append(("Late fee under section 234F", fee))
    lines.append(("Payable now, rounded to ₹10 (section 288B)", round10(total)))
    return {"fy": fy, "label": fy_label(fy), "tax": round(tax, 2), "tds": s["tds"], "tcs": round(tcs, 2), "advance": round(adv_t, 2),
            "self_assessment": round(sa_t, 2), "balance": round(max(0.0, left), 2), "refund": round(max(0.0, -whole), 2),
            "interest_234a": a["interest"], "months_234a": a["months"], "interest_234b": round(i234b, 2),
            "months_234b": s["b234"]["months"] if s["b234"]["applies"] else 0, "interest_234c": s["interest_234c"],
            "fee_234f": fee, "return_needed": needed, "return": duty, "interest_held": bool(s.get("interest_held")), "income": round(income, 2), "exempt": exempt, "total": round10(total), "due": rb.isoformat(), "on": on.isoformat(), "past_due": today > rb,
            "lines": [{"label": k, "amount": round(v, 2)} for k, v in lines]}


def nothing_yet(fy: int, today: date) -> dict:
    """standing() for a year with no sale, income, dividend or payment entered: what to add, never "nothing left to pay" (Release 236)."""
    return {"fy": fy, "tax": 0.0, "tds": 0.0, "tcs": 0.0, "advance": 0.0, "self_assessment": 0.0, "paid": 0.0, "left": 0.0, "interest": 0.0, "fee": 0.0,
            "net": 0.0, "status": "empty", "amount": 0.0, "running": today <= date(fy + 1, 3, 31),
            "steps": [f"Nothing is entered for {fy_label(fy)} yet, so what you owe isn't known. Add your salary and other income, and upload your trades."]}


def standing(fy: int, s: dict, tax: float, payments: list[dict], today: date, p: dict | None = None) -> dict:
    """tax106: the year's estimated tax with every tax already paid taken off, as "still to pay" or "refund due", for any
    year, the one still running included. `s` is schedule()'s result, `p` payable()'s for a year that has ended (it adds
    the interest under section 234A and the section 234F fee once the due date has passed). For the year still running
    the interest is what has built up so far: section 234C on the instalments already due (section 234B starts only
    after 31 March). Each step in plain words."""
    advance, later = split_paid(fy, payments)
    adv_t, sa_t = round(sum(x["amount"] for x in advance), 2), round(sum(x["amount"] for x in later), 2)
    tds, tcs = s["tds"], s.get("tcs") or 0.0
    running = today <= date(fy + 1, 3, 31)
    paid = round(tds + tcs + adv_t + sa_t, 2)
    left = round(tax - paid, 2)
    if p:
        interest = round(p["interest_234a"] + p["interest_234b"] + p["interest_234c"], 2)
        fee = p["fee_234f"]
    else:
        interest = round(s["interest_234c"] + (s["b234"]["interest"] if s["b234"]["applies"] and not running else 0.0), 2)
        fee = 0.0
    net = round(left + interest + fee, 2)
    status = "to_pay" if net > 0.5 else "refund" if net < -0.5 else "settled"
    n_tds = f"{money(tds)} of TDS" + (f" and {money(tcs)} of TCS" if tcs else "")
    out = [f"Estimated tax for {fy_label(fy)}: {money(tax)}" + (" (the year is still running, so it can change)." if running else "."),
           f"Taken off: {n_tds}, {money(adv_t)} of advance tax ({len(advance)} payment{'' if len(advance) == 1 else 's'})"
           + (f" and {money(sa_t)} of self-assessment tax ({len(later)} payment{'' if len(later) == 1 else 's'})" if later else "")
           + f", {money(paid)} in all."]
    if s.get("interest_held"):
        out.append(held_step(fy))
    out.append(f"Tax less what is paid: {money(left)}" + (" (more has been paid than the tax)." if left < -0.005 else "."))
    if interest or fee:
        parts = []
        if p and p["interest_234a"]:
            parts.append(f"{money(p['interest_234a'])} under section 234A")
        b = p["interest_234b"] if p else (s["b234"]["interest"] if s["b234"]["applies"] and not running else 0.0)
        if b:
            parts.append(f"{money(b)} under section 234B")
        if (p["interest_234c"] if p else s["interest_234c"]):
            parts.append(f"{money(p['interest_234c'] if p else s['interest_234c'])} under section 234C")
        if fee:
            parts.append(f"the {money(fee)} late fee under section 234F")
        out.append("Added: interest of " + ", ".join(parts) + (" so far, on the instalments already due." if running else "."))
    if status == "to_pay":
        out.append(f"Still to pay: {money(net)}" + (", worked out from the dates and amounts you entered." if not running else
                                                     ". Advance tax still due by the coming dates is in the instalments table."))
    elif status == "refund":
        out.append(f"Refund due: {money(-net)}. The tax paid is more than the estimate; the department refunds the excess "
                   "once the return is processed (with interest under section 244A when it is due).")
    else:
        out.append("Nothing left to pay and no refund: what is paid matches the estimate.")
    return {"fy": fy, "tax": round(tax, 2), "tds": round(tds, 2), "tcs": round(tcs, 2), "advance": adv_t, "self_assessment": sa_t,
            "paid": paid, "left": left, "interest": interest, "fee": fee, "net": net, "status": status,
            "amount": round(abs(net), 2) if status != "settled" else 0.0, "running": running, "steps": out}


def _month(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%B %Y")


def steps(fy: int, net: float, due: bool, rows: list[dict], b234: dict, tcs: bool = False, moved: list[dict] | None = None) -> list[str]:
    """The working in plain words. `tcs`: whether TCS was entered (named beside TDS); `moved`: payments entered as
    advance tax but dated after 31 March, counted as self-assessment tax."""
    less = "less TDS and TCS" if tcs else "less TDS"
    note = [f"{money(p['amount'])} entered as advance tax on {datetime.fromisoformat(p['d']).strftime('%-d %B %Y')} is after "
            f"31 March, when advance tax for the year can no longer be paid, so it counts as self-assessment tax." for p in moved or []]
    if not due:
        return [f"The year's tax {less} is {money(net)}, below {money(THRESHOLD)}, so no advance tax is due "
                f"(section 208{'; section 404 of the Income-tax Act, 2025' if fy >= 2026 else ''}). Any tax left is paid "
                "as self-assessment tax before filing."] + note
    out = [f"The year's tax {less} is {money(net)}: {money(THRESHOLD)} or more, so advance tax is due."] + note
    for r in rows:
        if r["n"] < 3:
            line = (f"By {r['label']}: {r['pct'] * 100:g}% of {money(r['base'])} = {money(r['required'])}; paid by then "
                    f"{money(r['paid'])}.")
            if r["base"] < net - 0.5:
                line += " Gains and dividends that arose after this date are left out of it (they go into later instalments)."
        else:
            line = f"By {r['label']}: all of {money(net)}; paid by then {money(r['paid'])}."
            if r["late"] > 0.5:
                line += (f" Of the tax, {money(r['late'])} is on gains and dividends that arose after 15 March: there's no "
                         f"234C interest on it when paid by 31 March (paid by 31 March: {money(r['paid_by_31_march'])}).")
        if r["status"] == "passed":
            if r["tolerated"]:
                line += f" Short by {money(r['short'])}, but {TOLERANCE[r['n']] * 100:g}% or more was paid, so there's no interest on it."
            elif r["interest_234c"]:
                line += (f" Short by {money(r['short'])}: section 234C interest of 1% a month for {r['months']} "
                         f"month{'s' if r['months'] > 1 else ''} = {money(r['interest_234c'])}.")
        elif r["to_pay"] > 0:
            line += f" Still to pay by then: {money(r['to_pay'])}."
        out.append(line)
    if b234["applies"]:
        line = (f"Advance tax paid by 31 March, {money(b234['paid'])}, is less than 90% of the tax ({money(b234['ninety_pct'])}), "
                f"so section 234B interest applies from 1 April on the shortfall of {money(b234['short'])}")
        if b234["self_assessment"] > 0:
            parts = [f"{money(p['base'])} for {p['months']} month{'s' if p['months'] > 1 else ''}" for p in b234["periods"]]
            line += (f". Self-assessment tax of {money(b234['self_assessment'])} was paid after 31 March; interest runs to each "
                     f"payment on the amount then outstanding and after it only on what is left: 1% a month on "
                     f"{', then '.join(parts) or money(0)} = {money(b234['interest'])}.")
        else:
            line += (f": 1% a month on {money(floor100(b234['short']))} for {b234['months']} months (April to "
                     f"{_month(b234['until'])}) = {money(b234['interest'])}.")
        if b234["fully_paid"] and b234["self_assessment"] > 0:
            line += f" The shortfall was fully paid in {_month(b234['until'])}, so the interest stops there."
        elif b234["to_today"]:
            line += (f" {money(b234['unpaid'])} is still unpaid, so the interest is counted to today ({_month(b234['until'])}) "
                     "and goes up by 1% of it each month until it is paid.")
        else:
            line += (f" {money(b234['unpaid'])} is still unpaid; the interest is shown as if it is paid by the return's due "
                     f"date, {datetime.fromisoformat(b234['return_by']).strftime('%-d %B %Y')}.")
        out.append(line)
    return out


# ---------- the user's figures ----------
def _key(uid: str) -> str:
    return f"{KEY}{uid}"


def _amount(x) -> float:
    if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x < 0:
        return 0.0
    return round(min(float(x), MAX_AMOUNT), 2)


SOURCES = ("manual", "itr", "ais", "26as")       # where a line came from: typed in, or confirmed from an uploaded file
SOURCE_NAMES = {"manual": "Entered by you", "itr": "From your filed ITR", "ais": "From your AIS", "26as": "From your Form 26AS"}
MAX_LINES = 60                    # TDS and TCS lines a year


def _text(x, n: int) -> str:
    """A short label as stored: printable, trimmed, cut to n characters."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(x or "")).strip()[:n] if isinstance(x, (str, int)) and not isinstance(x, bool) else ""


def _src(x) -> str | None:
    return x if x in SOURCES and x != "manual" else None


def clean_line(x) -> dict | None:
    """One TDS or TCS line as stored (tax106): its kind, the section (194, 194A, 195...), the deductor or collector
    and its TAN (both optional), the amount, and where it came from."""
    if not isinstance(x, dict):
        return None
    a = _amount(x.get("amount"))
    if a <= 0:
        return None
    kind = "TCS" if str(x.get("kind") or "").upper() == "TCS" else "TDS"
    sec = re.sub(r"[^0-9A-Za-z()]", "", _text(x.get("section"), 16)).upper()[:12]
    tan = re.sub(r"[^0-9A-Za-z]", "", _text(x.get("tan"), 12)).upper()[:10]
    out = {"kind": kind, "section": sec, "who": _text(x.get("who"), 80), "amount": a}
    if tan:
        out["tan"] = tan
    if _src(x.get("src")):
        out["src"] = x["src"]
    return out


def clean_year(v) -> dict:
    """TDS and payments as stored, each checked: amounts 0 or more and capped, dates real. A payment may say whether it
    is advance or self-assessment tax and carry its challan's BSR code and serial number; `lines` are the TDS and TCS
    lines (tax106). `tds` is the one TDS figure of the year, as entered before lines were kept (and as the AIS upload in
    Connected accounts sets it): it is added to the lines."""
    v = v if isinstance(v, dict) else {}
    paid = []
    for p in v.get("paid") or []:
        if isinstance(p, dict) and isinstance(p.get("d"), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", p["d"]):
            try:
                date.fromisoformat(p["d"])
            except ValueError:
                continue
            a = _amount(p.get("amount"))
            if a > 0:
                row = {"d": p["d"], "amount": a}
                if p.get("kind") in ("advance", "self"):
                    row["kind"] = p["kind"]
                bsr, chl = re.sub(r"\D", "", _text(p.get("bsr"), 12))[:7], re.sub(r"\D", "", _text(p.get("challan"), 12))[:5]
                if bsr:
                    row["bsr"] = bsr
                if chl:
                    row["challan"] = chl
                if _src(p.get("src")):
                    row["src"] = p["src"]
                paid.append(row)
    lines = [ln for ln in (clean_line(x) for x in (v.get("lines") or [])[:MAX_LINES * 2] if isinstance(v.get("lines"), list)) if ln]
    out = {"tds": _amount(v.get("tds")), "lines": lines[:MAX_LINES], "paid": sorted(paid, key=lambda p: p["d"])[:MAX_PAYMENTS]}
    if v.get("tds_none") is True and not out["tds"] and not any(ln["kind"] == "TDS" for ln in lines):
        out["tds_none"] = True             # the person's own answer: no TDS was cut on the salary (tds_question)
    return out


def credits(v: dict) -> tuple[float, float]:
    """(TDS, TCS) of a stored year: the lines of each kind, and the one TDS figure entered before lines were kept."""
    tds = v.get("tds") or 0.0
    tcs = 0.0
    for ln in v.get("lines") or []:
        if ln["kind"] == "TCS":
            tcs += ln["amount"]
        else:
            tds += ln["amount"]
    return round(tds, 2), round(tcs, 2)


def load(uid: str) -> dict:
    got = db.json_value(db.get_setting(_key(uid)), {})
    got = got if isinstance(got, dict) else {}
    years = got.get("years") if isinstance(got.get("years"), dict) else {}
    return {"remind": bool(got.get("remind")),
            "years": {int(k): clean_year(v) for k, v in years.items() if str(k).isdigit() and 2000 <= int(k) <= 2100}}


def _save(uid: str, data: dict):
    db.set_setting(_key(uid), json.dumps({"uid": uid, "remind": data["remind"],
                                          "years": {str(k): v for k, v in data["years"].items()}}, separators=(",", ":")))


def save_year(uid: str, fy: int, v: dict):
    data = load(uid)
    data["years"][fy] = clean_year(v)
    _save(uid, data)


def set_remind(uid: str, on: bool):
    if not on and not db.get_setting(_key(uid)):
        return                       # nothing saved: nothing to turn off
    data = load(uid)
    data["remind"] = bool(on)
    _save(uid, data)


def delete(uid: str):
    """The figures and the reminder choice, at once."""
    db.delete_setting(_key(uid))


# ---------- reminders ----------
def reminder_text(d: dict, days: int) -> tuple[str, str]:
    """(subject, text) for one reminder. No amounts: those stay on the page."""
    when = "tomorrow" if days == 1 else f"in {days} days"
    subject = f"Advance tax: the {d['label']} instalment is {when}"
    text = (f"The advance tax instalment of {d['label']} is due {when}: by then, {d['pct'] * 100:g}% of the year's tax "
            f"(less TDS) is due, counting what was paid before.\n\n"
            f"Your figures: {settings.PUBLIC_SITE_URL}/money/tax-tools?tab=advance\n\n"
            "Dates as the Income-tax Act sets them. Facts, not tax advice; check with a chartered accountant.")
    return subject, text


def reminder_email(d: dict, days: int, visitor: bool = False) -> tuple[str, str, str]:
    """(subject, html, text) for one reminder in the shared email design: the instalment, its date and the share of the
    year's tax due by then as tiles, and a button to the page with the person's own figures. No amounts here. `visitor`
    (remind145): for an address left on the public advance tax page, its button and footer lead there, not into the app."""
    from . import email_kit as kit
    page = "/tax/advance-tax" if visitor else "/money/tax-tools?tab=advance"
    subject, _ = reminder_text(d, days)
    when = "tomorrow" if days == 1 else f"in {days} days"
    due = date.fromisoformat(d["date"])
    html, text = kit.render(
        f"Advance tax is due {when}", [
            kit.tiles([kit.Tile("Instalment", f"{d['n'] + 1} of 4"), kit.Tile("Due by", f"{due:%a} {due.day} {due:%b}", sub=str(due.year)),
                       kit.Tile("Share of the year's tax", f"{d['pct'] * 100:g}%", sub="paid by then, less TDS")]),
            kit.para(f"By {d['label']}, {d['pct'] * 100:g}% of the year's tax (less TDS) is due, counting what was paid before."),
        ], kit.Footer(why=("You get this because you asked for advance tax reminders on stratlab.studio and confirmed it." if visitor
                           else "You get this because you turned on advance tax reminders."), unsubscribe="Stop advance tax reminders",
                      manage=page,       # where the reminders are turned on and off (R69-002)
                      legal="Dates as the Income-tax Act sets them. Facts, not tax advice; check with a chartered accountant."),
        # the header's date is the day the email goes out, as on every other email; the due date is in the tiles (R6V-016)
        label="Advance tax", date=kit.fmt_date(due - timedelta(days=days), year=False, weekday=True),
        summary=f"The {d['label']} instalment is due {when}.",
        cta=(("Work out your amount" if visitor else "Open your advance tax figures"), page), subject=subject)
    return subject, html, text


def reminders_due(today: date) -> list[tuple[dict, int]]:
    """(due date, days before) for the reminders that go out today."""
    out = []
    for fy in (today.year - 1, today.year):
        for d in due_dates(fy):
            for n in REMIND_DAYS:
                if date.fromisoformat(d["date"]) - timedelta(days=n) == today:
                    out.append((d, n))
    return out


def subscribers() -> list[str]:
    out = []
    for _, raw in db.all_settings_with_prefix(KEY):
        got = db.json_value(raw, {})
        if isinstance(got, dict) and got.get("remind") and got.get("uid"):
            out.append(got["uid"])
    return out


_current: tuple[dict, int] | None = None        # the reminder the job is sending now (send() keeps its three arguments)


def send(profile: dict, subject: str, text: str) -> bool:
    """Email (to a confirmed address, with an unsubscribe link) and a phone notification, where set up."""
    sent = False
    to = alerts.newsletter_email(profile)
    if to and alerts.email_confirmed(profile) and alerts.email_ready():
        try:
            from . import email_kit as kit
            if _current:
                _, html, plain = reminder_email(*_current)
            else:
                html, plain = kit.message(subject, text, "/money/tax-tools?tab=advance", "Advance tax",
                                          "You get this because you turned on advance tax reminders.")
            html, plain, headers = kit.finish(html, plain, profile["id"], "advance_tax")
            alerts.send_email(to, subject, plain, html=html, headers=headers)
            sent = True
        except Exception as e:
            print("advance tax reminder email failed:", str(e)[:160])
    quiet = {**profile, "alert_email": None, "email": None}         # never a second email
    try:
        if alerts.jobs_for(quiet, "", ""):
            alerts.notify(quiet, subject, text.split("\n\n")[0], url="/money/tax-tools?tab=advance")
            sent = True
    except Exception as e:
        print("advance tax reminder push failed:", str(e)[:160])
    return sent


class Job:
    """Checks every ten minutes; each reminder is marked in the database before it goes, so it goes once."""

    def __init__(self):
        self.status = {"last_run": None, "sent": 0, "last_error": None}

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="advance-tax").start()

    def _loop(self):
        while True:
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("tax-reminders", lambda: self.tick(datetime.now(ZoneInfo("UTC"))), self.status, "advance tax")
            time.sleep(600)

    def visitors(self, run, d: dict, n: int) -> int:
        """remind145: the same reminder to each confirmed address from the public advance tax page (tax_remind), at most VISITORS_PER_DAY
        of them so the email service's daily limit keeps room for everything else (past that, the rest miss this one reminder)."""
        from . import email_kit as kit, tax_remind
        if not alerts.email_ready():
            return 0
        sent = 0
        subject, html0, text0 = reminder_email(d, n, visitor=True)
        for vid, to in tax_remind.confirmed():
            if run.seen(vid):
                continue
            if sent >= VISITORS_PER_DAY:
                break
            run.beat()
            run.record(vid)                    # before the send: a kill in between drops one, never doubles
            try:
                html, plain, headers = kit.finish(html0, text0, vid, tax_remind.UNSUB)
                alerts.send_email(to, subject, plain, html=html, headers=headers)
                sent += 1
            except Exception as e:
                print("advance tax visitor reminder failed:", type(e).__name__)
        return sent

    def tick(self, now: datetime) -> int:
        try:
            from . import tax_remind
            tax_remind.prune(now)                  # remind145: unconfirmed visitor addresses erased after 8 days, once a day
        except Exception as e:
            print("tax reminder prune:", type(e).__name__)
        tz, at = REMIND_AT
        local = now.astimezone(ZoneInfo(tz))
        if local.strftime("%H:%M") < at:
            return 0
        sent = 0
        for d, n in reminders_due(local.date()):
            run = run_marks.claim(f"{RUN_KEY}{d['date']}:{n}", local.date().isoformat(), once=True)      # or the run a restart cut short
            if not run:
                continue
            subject, text = reminder_text(d, n)
            for uid in subscribers():
                if run.seen(uid):
                    continue
                run.beat()
                try:                               # one subscriber's failure never stops the rest
                    profile = db.get_profile(uid)
                    if profile:                    # remind135 (owner, 5 Dec): every plan; was Basic (DP2-004)
                        globals()["_current"] = (d, n)
                        run.record(uid)            # before the send: a kill in between drops one, never doubles
                        sent += send(profile, subject, text)
                except Exception as e:
                    print("advance tax reminder failed:", type(e).__name__)
            sent += self.visitors(run, d, n)
            run.done()
        self.status.update(last_run=now.isoformat(), sent=sent, last_error=None)
        return sent
