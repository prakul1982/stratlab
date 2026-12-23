"""feat207cal: "Add to my calendar" on the tax pages. The next four advance-tax due dates and the next income-tax return due
date, as one calendar file (.ics, for Apple Calendar and Outlook) and as a Google Calendar link per date.

Every date comes from a rule, never a year written here:
- Advance tax: 15 June, 15 September, 15 December and 15 March (money_advance_tax.INSTALMENTS, sections 207 to 211; section
  404 of the Income-tax Act, 2025 from tax year 2026-27): the next four on or after today in India. A due date's own day
  still counts as ahead until it ends in India, as the tax landing and the advance-tax schedule have it.
- The return: 31 July after the year for a return with no business income, or the date the CBDT extended it to where
  tax_due.py's table knows one (tax_due.due(fy, "no_business")): the first such date on or after today. The event's notes
  name the year's other return dates (business income, a tax audit) from the same table.

Each event is an all-day event with a stable id (the same date always has the same UID, so importing the file again
updates it), a reminder at 9:00 three days before, and a link back to StratLab's advance-tax calculator. Public, no
account, nothing about the visitor in it, so the file is the same for everyone on a given day and is cached. Facts only."""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from . import tax_due
from .config import settings
from .money_advance_tax import INSTALMENTS

IST = timezone(timedelta(hours=5, minutes=30))
ADVANCE_COUNT = 4
REMIND_DAYS = 3
# all-day events start at midnight, so a reminder 2 days and 15 hours before it is 9:00 three days before the date
ALARM_TRIGGER = "-P2DT15H"
CALC_PATH = "/tax/advance-tax"
FILENAME = "stratlab-tax-dates.ics"
ORDINAL = ("1st", "2nd", "3rd", "4th")


def today_ist(now: datetime | None = None) -> date:
    return (now or datetime.now(timezone.utc)).astimezone(IST).date()


def fy_of(d: date) -> int:
    """The financial year a day falls in, by its first year: 2026 for 1 April 2026 to 31 March 2027."""
    return d.year if d.month >= 4 else d.year - 1


def fy_label(fy: int) -> str:
    return f"FY {fy}-{str(fy + 1)[2:]}"


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def advance_dates(today: date, count: int = ADVANCE_COUNT) -> list[dict]:
    """The next `count` advance-tax due dates on or after `today`, in date order, each with its financial year, its place in
    that year (0 = June ... 3 = March) and the cumulative share of the year's tax due by it."""
    out: list[dict] = []
    fy = fy_of(today) - 1                      # the year before's March instalment can still be ahead in January to March
    while len(out) < count:
        for n, (m, d, pct) in enumerate(INSTALMENTS):
            day = date(fy if m >= 4 else fy + 1, m, d)
            if day >= today and len(out) < count:
                out.append({"date": day, "fy": fy, "n": n, "pct": pct})
        fy += 1
    return out


def return_date(today: date) -> dict:
    """The first return due date (no business income) on or after `today`: the Act's 31 July, or the CBDT's extension where
    tax_due knows one. A date extended past today for the year just ended is the one shown, not next year's."""
    fy = fy_of(today) - 1
    while True:
        x = tax_due.due(fy, "no_business")
        if x["date"] >= today:
            return {"date": x["date"], "fy": fy, "extended": x["extended"], "statutory": x["statutory"], "source": x["source"]}
        fy += 1


def _link(campaign: str) -> str:
    return f"{settings.PUBLIC_SITE_URL}{CALC_PATH}?" + urlencode({"utm_source": "calendar", "utm_medium": "ics", "utm_campaign": campaign})


def events(today: date | None = None) -> list[dict]:
    """The five dates in date order, each as {id, kind, date, title, detail, link}."""
    today = today or today_ist()
    out = []
    for a in advance_dates(today):
        d, share = a["date"], round(a["pct"] * 100)
        what = "the whole of" if a["n"] == 3 else f"{share}% of"
        out.append({
            "id": f"advance-tax-{d.isoformat()}", "kind": "advance", "date": d, "fy": a["fy"],
            "title": f"Advance tax due: {ORDINAL[a['n']]} instalment, {fy_label(a['fy'])}",
            "short": f"Advance tax, {ORDINAL[a['n']]} instalment",
            "detail": (f"By {_day(d)}, {what} the year's advance tax should be paid ({share}% cumulative, {fy_label(a['fy'])}). "
                       "Advance tax is due when the year's tax less TDS is ₹10,000 or more (section 208; section 404 of the Income-tax "
                       "Act, 2025 from FY 2026-27). A shortfall draws interest under section 234C."),
            "link": _link("advance"),
        })
    r = return_date(today)
    ext = (f" (extended from {r['statutory'].day} {r['statutory']:%B} by {r['source']})" if r["extended"] else "")
    out.append({
        "id": f"itr-due-fy{r['fy']}", "kind": "itr", "date": r["date"], "fy": r["fy"],
        "title": f"Income tax return due, {fy_label(r['fy'])}",
        "short": "Income tax return (ITR)",
        "detail": (f"The {fy_label(r['fy'])} return with no business income is due by {_day(r['date'])}{ext} (section 139(1)). "
                   + tax_due.return_dates(r["fy"])),
        "link": _link("itr"),
    })
    return sorted(out, key=lambda e: (e["date"], e["kind"]))


def google_link(e: dict) -> str:
    """Google Calendar's "add event" address for one all-day date (its end date is the day after, as Google takes it). A link
    can't carry a reminder: Google uses the calendar's own default notification."""
    d: date = e["date"]
    q = {"action": "TEMPLATE", "text": e["title"], "dates": f"{d:%Y%m%d}/{d + timedelta(days=1):%Y%m%d}",
         "details": f"{e['detail']}\n\nWork out your amount: {e['link'].replace('utm_medium=ics', 'utm_medium=google')}", "ctz": "Asia/Kolkata"}
    return "https://calendar.google.com/calendar/render?" + urlencode(q)


# ---------- the file (RFC 5545) ----------
def _text(s: str) -> str:
    """A TEXT value: backslash, semicolon and comma escaped, line breaks as \\n."""
    return (str(s or "").replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\r\n", "\n").replace("\n", r"\n"))


def _fold(line: str) -> str:
    """Lines of at most 75 bytes, continued with a space (RFC 5545 3.1), never splitting a character."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def to_ics(evs: list[dict], now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StratLab//Tax dates//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:Tax dates (StratLab)", "X-WR-TIMEZONE:Asia/Kolkata",
             # India keeps one offset all year: the zone named for the calendar, though the all-day dates carry none
             "BEGIN:VTIMEZONE", "TZID:Asia/Kolkata", "BEGIN:STANDARD", "DTSTART:19700101T000000", "TZOFFSETFROM:+0530",
             "TZOFFSETTO:+0530", "TZNAME:IST", "END:STANDARD", "END:VTIMEZONE"]
    for e in evs:
        d: date = e["date"]
        desc = f"{e['detail']}\n\nWork out your amount on StratLab: {e['link']}\nDates from the Income-tax Act; not tax advice."
        lines += ["BEGIN:VEVENT", f"UID:{e['id']}@stratlab.studio", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}", f"SUMMARY:{_text(e['title'])}", f"DESCRIPTION:{_text(desc)}",
                  f"URL:{e['link']}", "CATEGORIES:Tax", "TRANSP:TRANSPARENT", "STATUS:CONFIRMED",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_text(e['short'] + ' due in ' + str(REMIND_DAYS) + ' days')}",
                  f"TRIGGER:{ALARM_TRIGGER}", "END:VALARM", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def public(today: date | None = None) -> dict:
    """What the page shows: the dates with their Google link, and where the file is."""
    today = today or today_ist()
    return {"as_of": today.isoformat(), "remind_days": REMIND_DAYS, "ics": "/public/tax-calendar.ics", "filename": FILENAME,
            "events": [{"id": e["id"], "kind": e["kind"], "date": e["date"].isoformat(), "label": _day(e["date"]), "fy": fy_label(e["fy"]),
                        "title": e["title"], "short": e["short"], "google": google_link(e)} for e in events(today)]}


def seconds_to_midnight(now: datetime | None = None) -> int:
    """How long today's answer holds: until midnight in India, when a date that just passed drops off (at most an hour)."""
    n = (now or datetime.now(timezone.utc)).astimezone(IST)
    nxt = datetime.combine(n.date() + timedelta(days=1), datetime.min.time(), IST)
    return max(60, min(3600, int((nxt - n).total_seconds())))
