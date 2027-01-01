"""Reminders for the tables somebody typed (Release 242): the few lists and rates no page a program can read keeps current for us. Admin
turned yellow when one was old, and nobody was told.

Each table says for itself when it needs a person, from what it holds (its own dates), never from a clock kept here. While one does, the
self-fixer's owner path mails it, at most once in EVERY days for each table (autofix.Check.remind), and it is listed under Needs your
attention until it is dealt with. The daily reads (rules_watch, universes.refresh_sp500, the holiday lists) keep most of them current by
themselves: a reminder means the reading failed for long enough to matter, or that the change is one only a release can make."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import autofix

EVERY = 14                         # days between two mails about the same table
SP500_OLD = 100                    # days: about one quarter's index review
RATES_LATE = 10                    # days into a quarter with the last quarter's small savings rates still in use
GROUPS_OLD = 365
CHANGE_AHEAD = 21                  # days before an announced market change that the times here don't have
IN_CODE = "This is changed in the code: ask for it in the next work session on StratLab."


def _d(day: str | date) -> str:
    d = day if isinstance(day, date) else date.fromisoformat(day)
    return f"{d.day} {d:%b %Y}"


def sp500(today: date) -> tuple[str | None, str]:
    from . import universes
    doc = universes.sp500_doc()
    age = (today - date.fromisoformat(doc["as_of"])).days
    return (f"the list is of {_d(doc['as_of'])}, {age} days old: the weekly read of it hasn't worked since." if age > SP500_OLD else None,
            "Open Admin → Data → Jobs → Daily read of rates and funds and press Run now; its lines say why the list wasn't taken. " + IN_CODE)


def small_savings(today: date) -> tuple[str | None, str]:
    from . import fixed_income as F
    end = date.fromisoformat(F.SMALL_SAVINGS["to"])
    late = (today - end).days
    return (f"the rates in use are for {F.SMALL_SAVINGS['quarter']}, which ended on {_d(end)}: the new quarter's couldn't be read." if late > RATES_LATE else None,
            "Look for the quarter's rates in the finance ministry's notice, then open Admin → Checks → Rates and rules and press Read the sources now. " + IN_CODE)


def epf(today: date) -> tuple[str | None, str]:
    """The rate for a financial year is recommended in February or March and paid by the summer: past June with the year before's still in use
    is worth a look."""
    from . import owner_rates
    now = owner_rates.ITEMS["epf"]["now"]()
    due = today.year - 1 if today >= date(today.year, 6, 1) else today.year - 2
    return (f"the rate in use ({now['rate']:g}%) was declared for FY {owner_rates.fy_label(now['fy'])}; FY {owner_rates.fy_label(due)}'s should be out." if now["fy"] < due else None,
            "Check the labour ministry's release for the year's EPF rate; if it changed, open Admin → Checks → Rates and rules. " + IN_CODE)


def tax_rules(today: date) -> tuple[str | None, str]:
    from . import tax_total as T
    ends = date(T.LAST_FY + 1, 3, 31)
    fy = f"FY {T.LAST_FY + 1}-{str(T.LAST_FY + 2)[2:]}"
    gone = today > ends
    return (f"the tax rules {'ended' if gone else 'end'} with FY {T.LAST_FY}-{str(T.LAST_FY + 1)[2:]} on {_d(ends)}; {fy}'s slabs and rates "
            f"{'are' if gone else 'will be'} missing." if today >= date(ends.year, 2, 15) else None,
            f"Once the Finance Act is out, {fy} has to be added. " + IN_CODE)


def market_times(today: date) -> tuple[str | None, str]:
    from .data import sessions as S
    ahead = next(((day, what) for day, what in sorted(S.COMING) if today >= date.fromisoformat(day) - timedelta(days=CHANGE_AHEAD)), None)
    return (f"from {_d(ahead[0])}: {ahead[1]}." if ahead else None, "Check the exchange's circular that it still stands. " + IN_CODE)


def holidays_package(today: date) -> tuple[str | None, str]:
    """Markets whose holidays come from the calendar package, not from an exchange's own list."""
    from .data import calendar as C
    short = [r for r in C.all_coverage(today) if r["market"] not in C.LISTED and r["state"] == "warn"]
    return ("holidays run out for " + ", ".join(f"{r['name']}" + (f" on {_d(r['known_until'])}" if r["known_until"] else "") for r in short) + "." if short else None,
            "The exchange_calendars package needs its yearly update (requirements.txt). " + IN_CODE)


def groups(today: date) -> tuple[str | None, str]:
    from . import universes as U
    age = (today - datetime.strptime(U.TYPED_ON, "%d %b %Y").date()).days
    return (f"the hand-picked US, UK, European, Japanese and coin groups, and the main stocks of each sector chart, were last checked on {U.TYPED_ON}." if age > GROUPS_OLD else None,
            "Check that every company in them still trades and is still among the largest. " + IN_CODE)


def rules_review(today: date) -> tuple[str | None, str]:
    from . import rules
    due = [r for r in rules.review_status(today) if r["due"]]
    return ("due for a check against their official sources: " + ", ".join(r["label"].lower() if r["label"] != "Income tax" else "income tax" for r in due) + "." if due else None,
            "Admin → Checks → Rates and rules lists every rule with its source and the day it was last checked. " + IN_CODE)


TABLES = {
    "sp500": ("S&P 500 list", sp500, "/admin/data/jobs?job=daily-reads"),
    "small-savings": ("Small savings rates", small_savings, "/admin/checks/rules"),
    "epf": ("EPF rate", epf, "/admin/checks/rules"),
    "tax-rules": ("Tax rules for the next year", tax_rules, "/admin/checks/rules"),
    "market-times": ("Market hours and contract rules", market_times, "/admin/checks/rules"),
    "holiday-package": ("Holidays of the other markets", holidays_package, "/admin/data/holidays"),
    "groups": ("Ready-made groups", groups, "/admin/checks/rules"),
    "rules-review": ("Rates and rules", rules_review, "/admin/checks/rules"),
}


def checks(today: date | None = None) -> list[autofix.Check]:
    today = today or datetime.now(autofix.IST).date()
    out = []
    for id, (name, fn, to) in TABLES.items():
        try:
            problem, action = fn(today)
        except Exception as e:              # a table that can't be read is itself something to look at, and never hides the others
            problem, action = f"couldn't be checked: {str(e)[:120] or type(e).__name__}", IN_CODE
        out.append(autofix.Check(id=f"table:{id}", name=name, problem=problem, owner_only=True, ours=True, remind=EVERY, action=action, to=to))
    return out


autofix.source(checks)
