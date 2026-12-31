"""follow211 (owner, 23 Dec: "seems nice ideas"): follow a company by email.

A person presses Follow on a company's page and confirms a sheet that says what is mailed and how often. Nobody is followed for them, and a
watchlist is not a follow. Then, once a morning at most, one email holds what is new for all the companies they follow; a morning with
nothing new sends nothing.

What is mailed, all read from what the app already stores (this module reads no source and asks no AI):
- results: the filed quarter against the same quarter a year before (the company's results-day note, else its stored page's quarters);
- dividends and other corporate actions, as the company announced them (corp_actions' calendar);
- promoter and large-holder changes: promoters' trades and takeover-code disclosures (deals), Schedule 13D and 13G in the US (us_holders),
  and the promoter group's share when a new shareholding pattern is filed (shareholders);
- credit rating actions (redflags' stored filings, and the ratings the company engine read);
- the company's analysis: a promise of its management met or missed, or its promoters' pledge changed (company_engine/changes' card). The
  checks of the filings are not mailed: they have an audience of their own.
Facts with the filing's link, never what to do about them.

Rules:
- one email a person a day at most (`mailed` on their row), all their companies in it, in the morning pass of the lifecycle sweep's hourly job;
- an event goes to a person once: its key is claimed on their row, atomically, before the send, and given back when the send fails. Only
  events from the day they followed on, at most LOOKBACK days old. Results that already went in a results-day note (engine_mail) are not
  sent again, and a company followed here is left out of those notes;
- every email carries a one-click link for each company in it and one for all (List-Unsubscribe too); Settings lists and stops them;
- each plan keeps a number of companies (plans.PLANS "follows"); over it (a plan that ended), the first ones followed are mailed;
- the site: Admin's switch, a daily cap, and engine_mail's reserve of the mail service's own daily limit. Whoever waited longest goes first.
Kept in app_settings: KEY+uid (one small row a person, old event keys dropped), CONF and STATS (STATS_DAYS days of counts)."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from . import db, half_years
from . import email_kit as kit
from .plans import IST

KEY = "cofollow:u:"                  # {"uid", "items": [{"r", "s", "name", "since", "known"}], "sent": {key: day}, "mailed", "tries", "paused"}
CONF = "cofollow:conf"               # {"on", "daily_max"}
STATS = "cofollow:stats"             # {India day: {"sent", "events", "errors", "unsub", "followed"}}
KIND = "company_follow"              # its kind among the lifecycle emails (Admin's preview and test)
CATEGORY = "follows"                 # the unsubscribe type of all of it; one company's is ONE + "IN:TCS"
ONE = "follow:"
NAME = "emails about the companies you follow"
DEFAULTS = {"on": True, "daily_max": 150}
DAILY_CEILING = 1000                 # the most Admin can set the daily cap to
HOURS = (8, 12)                      # India time: the morning pass runs from 8 am, and again each hour to noon for what failed or waited
LOOKBACK = 7                         # an event older than this is not news any more (days)
HOLD_DAYS = 2                        # results wait this long for their year-before figures to be stored; then they go as filed
KEEP_SENT = 45                       # a sent event's key is kept this long...
KEEP_ACTION = 150                    # ...a corporate action's longer: its row stays in the calendar until a month after its ex-date
TRIES = 3                            # sends tried for one person in one day
DEALS_SHOWN = 4                      # disclosures of one company written out in one email; the rest are counted, with a link
COMPANIES_SHOWN = 20                 # companies in one email; the rest wait for the next morning
STATS_DAYS = 60
LEGAL = "Facts from the companies' filings and StratLab's stored figures. Not investment advice."
REGIONS = ("IN", "US")


class FollowError(ValueError):
    """A follow that can't be made; the message says why. `limit`: the plan's number is reached."""

    def __init__(self, message: str, limit: bool = False):
        super().__init__(message)
        self.limit = limit


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _india_day(now: datetime) -> date:
    return now.astimezone(IST).date()


def _iso(v) -> str:
    s = str(v or "")[:10]
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        return ""


# ---------- the switch, the cap and the counts ----------
def conf() -> dict:
    """{"on", "daily_max"}. When the choice can't be read, off: nothing is mailed on a guess."""
    try:
        got = db.json_value(db.get_setting(CONF), {})
    except Exception:
        return {**DEFAULTS, "on": False}
    out = dict(DEFAULTS)
    if isinstance(got.get("on"), bool):
        out["on"] = got["on"]
    if isinstance(got.get("daily_max"), int):
        out["daily_max"] = max(0, min(DAILY_CEILING, got["daily_max"]))
    return out


def set_conf(on: bool | None = None, daily_max: int | None = None) -> dict:
    def go(raw):
        have = db.json_value(raw, {})
        if on is not None:
            have["on"] = bool(on)
        if daily_max is not None:
            have["daily_max"] = max(0, min(DAILY_CEILING, int(daily_max)))
        return json.dumps(have)
    db.update_setting(CONF, go)
    return conf()


def _count(now: datetime, **n: int) -> None:
    """Add to the day's counts; a count that can't be kept is logged and nothing else."""
    day = _india_day(now)
    cut = (day - timedelta(days=STATS_DAYS)).isoformat()

    def go(raw):
        have = {k: v for k, v in db.json_value(raw, {}).items() if k >= cut and isinstance(v, dict)}
        row = have.setdefault(day.isoformat(), {})
        for k, v in n.items():
            row[k] = int(row.get(k) or 0) + v
        return json.dumps(have)
    try:
        db.update_setting(STATS, go)
    except Exception as e:
        print("follow emails: counts not kept:", str(e)[:120])


def _take_slot(now: datetime, cap: int) -> bool:
    """One of the day's sends across the site, taken before the email goes: False when the cap is reached (or can't be counted)."""
    day, won = _india_day(now).isoformat(), []

    def go(raw):
        won.clear()
        have = db.json_value(raw, {})
        row = dict(have.get(day) or {})
        if int(row.get("sent") or 0) >= cap:
            return None
        row["sent"] = int(row.get("sent") or 0) + 1
        won.append(1)
        return json.dumps({**have, day: row})
    db.update_setting(STATS, go)
    return bool(won)


def available() -> bool:
    """Whether a follow can be offered: Admin has it on and email is set up."""
    from . import alerts
    return bool(conf()["on"] and alerts.email_ready())


# ---------- a person's follows ----------
def row_of(uid: str) -> dict:
    got = db.json_value(db.get_setting(KEY + uid), {}) if uid else {}
    return got if isinstance(got, dict) else {}


def _items(row: dict) -> list[dict]:
    return [i for i in row.get("items") or [] if isinstance(i, dict) and i.get("r") in REGIONS and i.get("s")]


def limit_for(profile: dict) -> int:
    from . import plans
    return plans.limit_of(profile, "follows")


def view(profile: dict) -> dict:
    """For the Follow button and Settings: the companies followed (which of them are mailed on this plan), the plan's number, whether the
    emails are paused, and where they go."""
    from . import lifecycle
    row, cap = row_of(profile["id"]), limit_for(profile)
    items = _items(row)
    return {"items": [{"region": i["r"], "symbol": i["s"], "name": i.get("name") or i["s"], "since": i.get("since"), "mailed": n < cap}
                      for n, i in enumerate(items)],
            "used": len(items), "limit": cap, "paused": bool(row.get("paused")), "last": row.get("mailed") or None,
            "email": lifecycle.address(profile), "available": available(), "limits": limits()}


def limits() -> dict:
    from .plans import PLANS
    return {p: PLANS[p]["follows"] for p in ("free", "basic", "pro")}


def follow(profile: dict, region: str, symbol: str, name: str | None, now: datetime | None = None) -> dict:
    """Follow one company, from the person's own confirmation only. What is already announced is known from the start, so the first email
    holds what comes after. Following again changes nothing, but turns paused emails back on (the sheet says so)."""
    from . import lifecycle
    from .plans import PLANS, bigger_plan, plan_of
    if region not in REGIONS or not symbol:
        raise FollowError("Follow works for companies listed in India and the US.")
    if not lifecycle.address(profile):
        raise FollowError("Your account has no email address to send to.")
    uid, cap, now = profile["id"], limit_for(profile), _now(now)
    known = [e["key"] for e in _actions(region, symbol, _india_day(now))]
    full: list[int] = []
    added: list[int] = []

    def go(raw):
        full.clear()
        added.clear()
        row = db.json_value(raw, {})
        items = _items(row)
        if not any(i["r"] == region and i["s"] == symbol for i in items):
            if len(items) >= cap:
                full.append(len(items))
                return None
            added.append(1)
            items.append({"r": region, "s": symbol, "name": str(name or symbol)[:120], "since": _india_day(now).isoformat(), "known": known[:40]})
        return json.dumps({**row, "uid": uid, "items": items, "paused": False}, ensure_ascii=False)
    db.update_setting(KEY + uid, go)
    if full:
        plan = plan_of(profile)
        nxt = bigger_plan(plan, "follows")
        more = f" {nxt} follows up to {PLANS[nxt.lower()]['follows']}." if nxt else ""
        raise FollowError(f"You follow {full[0]} companies, the most the {PLANS[plan]['name']} plan mails about.{more} "
                          "You can stop one in Settings, Notifications.", limit=True)
    if added:
        _count(now, followed=1)
    return view(profile)


def unfollow(uid: str, region: str, symbol: str) -> bool:
    """Stop one company. True when it was followed. What was sent about it stays recorded, so following it again repeats nothing."""
    hit: list[int] = []

    def go(raw):
        hit.clear()
        row = db.json_value(raw, {})
        items = _items(row)
        kept = [i for i in items if not (i["r"] == region and i["s"] == symbol)]
        if len(kept) == len(items):
            return None
        hit.append(1)
        return json.dumps({**row, "items": kept}, ensure_ascii=False)
    db.update_setting(KEY + uid, go)
    return bool(hit)


def set_paused(uid: str, paused: bool) -> None:
    db.update_setting(KEY + uid, lambda raw: None if raw is None else json.dumps({**db.json_value(raw, {}), "paused": bool(paused)}, ensure_ascii=False))


def link_name(what: str) -> str | None:
    """What an unsubscribe link of this module turns off, in words; None when the link isn't one of its own."""
    if what == CATEGORY:
        return NAME
    if what.startswith(ONE):
        r, _, s = what[len(ONE):].partition(":")
        return f"emails about {s}" if r in REGIONS and s else None
    return None


def unsubscribe(uid: str, what: str, now: datetime | None = None) -> None:
    """A one-click link: one company, or all of it (paused: the list stays, and Settings turns it back on)."""
    row = row_of(uid)
    if what == CATEGORY:
        if row and not row.get("paused"):
            set_paused(uid, True)
            _count(_now(now), unsub=1)
        return
    r, _, s = what[len(ONE):].partition(":")
    if unfollow(uid, r, s):
        _count(_now(now), unsub=1)


def covers(profile: dict, region: str, symbol: str) -> bool:
    """Whether this person's follow email will carry the company's results, so a results-day note (engine_mail) leaves it out."""
    try:
        row = row_of(profile.get("id") or "")
        if not row or row.get("paused") or not conf()["on"]:
            return False
        return any(i["r"] == region and i["s"] == symbol for i in _items(row)[:limit_for(profile)])
    except Exception:
        return False


# ---------- what is new for one company, from the stored data ----------
def _event(key: str, kind: str, on: str | None, title: str, *, lines=(), url: str | None = None, link: str | None = None, **more) -> dict:
    return {"key": key, "kind": kind, "on": on, "title": title, "lines": [x for x in lines if x], "url": kit.safe_url(url),
            "link": link or "Read the filing", **more}


def _page(region: str, symbol: str, part: str = "") -> str:
    from urllib.parse import quote
    return kit.site(f"/research/{region}/{quote(symbol, safe='')}" + (f"#{part}" if part else ""))


_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def _quarter_end(label) -> date | None:
    """"Sep 2026" as its last day."""
    m, _, y = str(label or "").strip().partition(" ")
    if m[:3] not in _MONTHS or not y[:4].isdigit():
        return None
    mo, yr = _MONTHS[m[:3]], int(y[:4])
    return date(yr + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1)


def _amount(facts: dict, v: float) -> str:
    """A reported figure with its unit as the emails write it: ₹2,67,021 cr, $94,930 million, −₹12 cr."""
    unit = str(facts.get("unit") or ("$ million" if facts.get("region") == "US" else "₹ crore"))
    sign, _, word = unit.partition(" ")
    dp = 0 if abs(v) >= 100 else 1
    n = kit.indian(abs(v), dp) if sign == "₹" else f"{abs(v):,.{dp}f}"
    return f"{kit.MINUS if v < 0 else ''}{sign}{n} {'cr' if word == 'crore' else word}".strip()


def year_before_lines(facts: dict | None, filed: str) -> list[str]:
    """Revenue and net profit of the quarter just filed against the same quarter a year before, from the company's stored page; nothing
    unless the page already holds the quarter these results are for (ended within 95 days before the filing) and the year-ago one."""
    qs = [(q, _quarter_end(q.get("quarter"))) for q in (facts or {}).get("quarters") or [] if isinstance(q, dict)]
    qs = [(q, d) for q, d in qs if d]
    if not qs or not filed:
        return []
    now, end = max(qs, key=lambda x: x[1])
    if not 0 <= (date.fromisoformat(filed) - end).days <= 95:
        return []
    ago = next((q for q, d in qs if d.month == end.month and d.year == end.year - 1), None)
    if ago is None:
        return []
    out = []
    for name, k in (("Revenue", "sales"), ("Net profit", "profit")):
        v, a = now.get(k), ago.get(k)
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (v, a)):
            continue
        of = "the half-year to " if half_years.per(facts) == 6 else ""
        s = f"{name}: {_amount(facts, v)} in {of}{now['quarter']}, against {_amount(facts, a)} in {of}{ago['quarter']}"
        if a > 0 and v >= 0:                 # a change over a loss or to a loss isn't a percentage
            s += f" ({kit.delta((v / a - 1) * 100, 1)[1]})"
        out.append(s)
    return out


_cal: dict[str, dict[str, list[dict]]] | None = None        # one pass's results calendars by company (a calendar is thousands of rows)


def _filed_rows(region: str, symbol: str) -> list[dict]:
    """The company's rows of the results calendar whose filing has been seen; within a pass each calendar is read once."""
    from . import results
    if _cal is None:
        return [r for r in results.load(region)["rows"] if r.get("symbol") == symbol and isinstance(r.get("out"), dict)]
    if region not in _cal:
        by: dict[str, list[dict]] = {}
        for r in results.load(region)["rows"]:
            if isinstance(r.get("out"), dict):
                by.setdefault(str(r.get("symbol")), []).append(r)
        _cal[region] = by
    return _cal[region].get(symbol, [])


RESULT_LINES = ("Sales:", "Net profit:", "EBITDA margin:", "Operating margin:", "EPS:")          # rel225: the EBITDA margin was named the operating margin before


def _results(region: str, symbol: str, today: date) -> list[dict]:
    from . import engine_mail
    cut = (today - timedelta(days=LOOKBACK)).isoformat()
    out = []
    for r in _filed_rows(region, symbol):
        o = r["out"]
        day = _iso(o.get("at")) or _iso(r.get("date"))
        if not day or day < cut or day > (today + timedelta(days=1)).isoformat():
            continue
        lines: list[str] = []
        try:                                # the results-day note's own lines: the same words as the company's page
            n = engine_mail._note(region, symbol, "") or {}
            if n.get("state") == "ok" and _iso(n.get("date")) == day:
                lines = [str(x) for x in n.get("lines") or [] if str(x).startswith(RESULT_LINES)]
        except Exception as e:
            print("follow emails: results note not read:", region, symbol, str(e)[:100])
        if not lines:
            lines = year_before_lines(_facts(region, symbol), day)
        wait = False
        if not lines:
            wait = (today - date.fromisoformat(day)).days < HOLD_DAYS       # the year-before figures may be stored by tomorrow
            said = [f"{n.get('label')}: {n.get('value')}" for n in o.get("numbers") or [] if isinstance(n, dict) and n.get("value")][:3]
            from .results import said_by
            lines = said + ([f"{said_by(region).capitalize()}; the same quarter a year before isn't stored yet."] if said else [])
        out.append(_event(f"res:{day}", "results", day, "Results filed", lines=lines, url=o.get("url"), link="Read the results filing",
                          note_key=engine_mail.note_key(region, symbol, day), wait=wait))
    return out


def _facts(region: str, symbol: str) -> dict | None:
    from .intel import routes
    return routes.public_facts(region, symbol) if callable(routes.public_facts) else None


def name_of(region: str, symbol: str, listed: str | None = None) -> str:
    """The company's name as its stored page has it, else as the list of companies does."""
    try:
        return str((_facts(region, symbol) or {}).get("name") or listed or symbol)
    except Exception:
        return listed or symbol


def _actions(region: str, symbol: str, today: date) -> list[dict]:
    """The company's corporate actions still ahead (or just gone by) in the stored calendar. They have no announcement day, so what was
    there when the person followed is remembered on the follow ("known") and never mailed as news."""
    from . import corp_actions
    out = []
    try:
        rows = corp_actions.load_cached(region)["rows"]
    except Exception as e:
        print("follow emails: corporate actions not read:", str(e)[:100])
        return []
    cut = (today - timedelta(days=1)).isoformat()
    for r in rows:
        if r.get("symbol") != symbol or str(r.get("ex_date") or "") < cut:
            continue
        when = f"Ex-date {kit.fmt_date(r['ex_date'], weekday=True)}"
        if r.get("record_date") and r["record_date"] != r["ex_date"]:
            when += f", record date {kit.fmt_date(r['record_date'], weekday=True)}"
        elif r.get("record_date"):
            when += ", also the record date"
        out.append(_event(f"act:{r['id'].partition('|')[2]}", "action", None, str(r.get("text") or r.get("label") or "Corporate action"),
                          lines=[f"{when}. As the company announced it."], url=_page(region, symbol, "corporate-actions"),
                          link="Its corporate actions"))
    return out


def _holders(region: str, symbol: str, today: date) -> list[dict]:
    since = today - timedelta(days=LOOKBACK)
    out = []
    if region == "US":
        from . import redflags
        for h in redflags.holds.between("US", since, today + timedelta(days=1)):
            if h.get("symbol") != symbol:
                continue
            held = f"{h['pct']:g}% of the shares" if isinstance(h.get("pct"), (int, float)) else ""
            out.append(_event(f"hold:{str(h['id']).partition('|')[2]}", "holders", _iso(h["at"]), f"{h.get('holder') or 'A holder above 5%'}: {h.get('label') or 'Schedule 13'}",
                              lines=[", ".join(x for x in (held, f"filed {kit.fmt_date(_iso(h['at']))}") if x)], url=h.get("url")))
        return out
    from . import deals, shareholders
    for d in deals.recent_for(symbol, since.isoformat(), today):
        promoter = d.get("kind") == "insider" and d.get("relation") == "promoter"
        if not (promoter or d.get("kind") == "sast") or d.get("mode") == "esop" or deals.esop_trust(d.get("who")):
            continue
        after = f"{d['pct_after']:g}% of the shares held after it" if isinstance(d.get("pct_after"), (int, float)) else ""
        out.append(_event(f"deal:{d['id']}", "holders", _iso(d.get("filed") or d.get("date")), deals.describe(d), lines=[after], url=d.get("url"),
                          link="The disclosure", deal=True))
    q = shareholders.company(symbol).get("q") or {}
    ks = sorted(q)
    if len(ks) >= 2:
        a, b = q[ks[-2]] or {}, q[ks[-1]] or {}
        was, now, on = a.get("ppct"), b.get("ppct"), _iso(b.get("filed"))
        if on and all(isinstance(x, (int, float)) for x in (was, now)) and round(now, 2) != round(was, 2):
            word = lambda k: kit.fmt_date(k).split(" ", 1)[-1]                    # noqa: E731  ("Sep 2026")
            out.append(_event(f"shp:{ks[-1]}", "holders", on, f"Promoter holding: {now:.2f}% in {word(ks[-1])}, {was:.2f}% in {word(ks[-2])}",
                              lines=["From the quarter's shareholding pattern."], url=b.get("url"), link="The shareholding filing"))
    return out


RATING_FLAGS = ("rating_down", "rating_revised")


def _card(region: str, symbol: str) -> tuple[dict | None, str]:
    """(the company's latest card of changes, the India day its version was published)."""
    from .company_engine import changes
    c = changes.latest_card(region, symbol, "")
    if not isinstance(c, dict):
        return None, ""
    try:
        at = float((changes.versions(region, symbol) or [{}])[0].get("at") or 0)
    except (TypeError, ValueError, AttributeError):
        at = 0
    return c, datetime.fromtimestamp(at, timezone.utc).astimezone(IST).date().isoformat() if at else _iso(c.get("date"))


def _ratings(region: str, symbol: str, today: date, card: dict | None) -> list[dict]:
    """One event a filing day: the engine's reading of the letter (agency, action, rating) when there is one, else the filing as listed."""
    if region != "IN":
        return []
    from . import redflags
    out: dict[str, dict] = {}
    for r in redflags.flags.between("IN", today - timedelta(days=LOOKBACK), today):
        day = _iso(r.get("at"))
        if r.get("symbol") == symbol and r.get("category") in RATING_FLAGS and day:
            out[day] = _event(f"rate:{day}", "rating", day, str(r.get("label") or "Credit rating action"), lines=[str(r.get("subject") or "")[:200]], url=r.get("url"))
    for r in (card or {}).get("ratings") or []:
        day = _iso(r.get("date"))
        act = str(r.get("action") or "").replace("_", " ")
        what = " ".join(x for x in (r.get("agency"), f"{act} to" if act in ("upgraded", "downgraded") and r.get("rating") else act, r.get("rating")) if x)
        if not day or not what:
            continue
        more = ", ".join(x for x in (r.get("instrument"), f"was {r['previous']}" if r.get("previous") else "") if x)
        have = out.get(day)
        if have and have.get("read"):                 # several instruments in one letter: one event, a line each
            have["lines"].append(f"{what}{f' ({more})' if more else ''}")
        else:
            out[day] = _event(f"rate:{day}", "rating", day, f"Credit rating: {what}", lines=[more], url=r.get("url") or (have or {}).get("url"), read=True)
    return list(out.values())


def _analysis(region: str, symbol: str, card: dict | None, on: str) -> list[dict]:
    """What matters in the analysis's own changes: a promise of the management met or missed, the promoters' pledge changed. A rebuilt deck
    with neither is not news."""
    import hashlib
    if not card or not on:
        return []
    out = []
    link = _page(region, symbol)
    for p in card.get("promises") or []:
        if p.get("result") not in ("met", "missed") or not p.get("what"):
            continue
        k = hashlib.sha1("|".join(str(p.get(x)) for x in ("what", "said_on", "period", "result")).encode()).hexdigest()[:12]
        said = f"Said on {kit.fmt_date(_iso(p['said_on']))}" if _iso(p.get("said_on")) else ""
        nums = ", ".join(f"{w} {p[x]}" for w, x in (("target", "target"), ("reported", "actual")) if p.get(x) not in (None, ""))
        out.append(_event(f"ana:{k}", "analysis", on, f"Its management's target was {p['result']}: {p['what']}", lines=["; ".join(x for x in (said, nums) if x)], url=link,
                          link="Its analysis"))
    pl = card.get("pledge")
    if isinstance(pl, dict) and all(isinstance(pl.get(x), (int, float)) for x in ("from", "to")):
        out.append(_event(f"pledge:{pl.get('quarter')}", "analysis", on,
                          f"Promoters' shares pledged: {pl['to']:.2f}% in {pl.get('quarter')}, {pl['from']:.2f}% in {pl.get('since_quarter') or 'the quarter before'}",
                          lines=["From the quarter's shareholding pattern."], url=link, link="Its analysis"))
    return out


def events(region: str, symbol: str, today: date) -> list[dict]:
    """Everything recent about one company, from the stored data. A part that can't be read is left out and logged: its events are not
    recorded as sent, so they go the next morning."""
    out: list[dict] = []
    card, on = None, ""
    try:
        card, on = _card(region, symbol)
    except Exception as e:
        print("follow emails: analysis not read:", region, symbol, str(e)[:100])
    for part in (lambda: _results(region, symbol, today), lambda: _actions(region, symbol, today), lambda: _holders(region, symbol, today),
                 lambda: _ratings(region, symbol, today, card), lambda: _analysis(region, symbol, card, on)):
        try:
            out += part()
        except Exception as e:
            print("follow emails: a part not read:", region, symbol, type(e).__name__, str(e)[:100])
    return out


# ---------- the morning pass ----------
def _full_key(item: dict, ev: dict) -> str:
    return f"{item['r']}:{item['s']}:{ev['key']}"


def due_for(row: dict, items: list[dict], events_of, today: date, noted: dict | None = None) -> list[dict]:
    """[{"region", "symbol", "name", "events"}]: what this person hasn't been sent, for the companies mailed on their plan. `noted`: their
    lifecycle record (a results-day note already sent about a filing)."""
    sent = row.get("sent") or {}
    cut = (today - timedelta(days=LOOKBACK)).isoformat()
    out = []
    for i in items:
        since, known = i.get("since") or today.isoformat(), set(i.get("known") or [])
        evs = []
        for ev in events_of(i["r"], i["s"]):
            if _full_key(i, ev) in sent or ev["key"] in known or ev.get("wait"):
                continue
            if ev["on"] is not None and (ev["on"] < since or ev["on"] < cut):
                continue
            if ev.get("note_key") and ev["note_key"] in (noted or {}):
                continue
            evs.append(ev)
        if evs:
            out.append({"region": i["r"], "symbol": i["s"], "name": i.get("name") or i["s"], "events": evs})
    return out[:COMPANIES_SHOWN]


def _claim(uid: str, today: date, keys: list[str]) -> bool:
    """Record the day's email and its events on the person's row, unless one went today, they paused it, or an event is already recorded."""
    won: list[int] = []
    day = today.isoformat()
    cuts = {True: (today - timedelta(days=KEEP_ACTION)).isoformat(), False: (today - timedelta(days=KEEP_SENT)).isoformat()}

    def go(raw):
        won.clear()
        row = db.json_value(raw, {})
        sent = row.get("sent") or {}
        followed = {f"{i['r']}:{i['s']}:" for i in _items(row)}
        if row.get("paused") or row.get("mailed") == day or any(k in sent for k in keys) \
                or any(":".join(k.split(":", 2)[:2]) + ":" not in followed for k in keys):
            return None
        won.append(1)
        kept = {k: v for k, v in sent.items() if str(v) >= cuts[":act:" in k]}
        return json.dumps({**row, "sent": {**kept, **{k: day for k in keys}}, "mailed": day, "was": row.get("mailed")}, ensure_ascii=False)
    db.update_setting(KEY + uid, go)
    return bool(won)


def _release(uid: str, today: date, keys: list[str]) -> None:
    """A send that failed: the day and its events are given back, and the try counted."""
    day = today.isoformat()

    def go(raw):
        row = db.json_value(raw, {})
        tries = row.get("tries") if isinstance(row.get("tries"), dict) and row["tries"].get("day") == day else {"day": day, "n": 0}
        return json.dumps({**row, "sent": {k: v for k, v in (row.get("sent") or {}).items() if k not in set(keys)}, "mailed": row.get("was"),
                           "tries": {"day": day, "n": int(tries["n"]) + 1}}, ensure_ascii=False)
    db.update_setting(KEY + uid, go)


_nothing: dict[str, str] = {}            # uid -> the day there was nothing new for them (not worked out again that morning)


def run(now: datetime | None = None) -> int:
    """The morning's emails (called on the lifecycle job's hourly pass). Returns how many went."""
    global _cal
    _cal = {}
    try:
        return _run(now)
    finally:
        _cal = None


def _run(now: datetime | None) -> int:
    from . import alerts, engine_mail, lifecycle
    now = _now(now)
    today, day = _india_day(now), _india_day(now).isoformat()
    if not HOURS[0] <= now.astimezone(IST).hour < HOURS[1]:
        return 0
    c = conf()
    if not c["on"] or not alerts.email_ready():
        return 0
    rows = {k[len(KEY):]: db.json_value(v, {}) for k, v in db.all_settings_with_prefix(KEY)}
    waiting = [(u, r) for u, r in rows.items() if isinstance(r, dict) and _items(r) and not r.get("paused") and r.get("mailed") != day
               and _nothing.get(u) != day and not ((r.get("tries") or {}).get("day") == day and int(r["tries"].get("n") or 0) >= TRIES)]
    if not waiting:
        return 0
    waiting.sort(key=lambda x: (str(x[1].get("mailed") or ""), x[0]))          # whoever waited longest first, when the day's cap is short
    people = {p.get("id"): p for p in db.all_profiles()}
    kept: dict[tuple, list[dict]] = {}

    def events_of(r, s):
        if (r, s) not in kept:
            kept[(r, s)] = events(r, s, today)
        return kept[(r, s)]
    count = 0
    if len(_nothing) > 50000:
        _nothing.clear()
    for uid, row in waiting:
        p = people.get(uid)
        if not p or not lifecycle.address(p):
            continue
        try:
            items = _items(row)[:limit_for(p)]
            due = due_for(row, items, events_of, today, lifecycle.sent(uid))
            if not due:
                _nothing[uid] = day
                continue
            if not engine_mail.service_room() or not _take_slot(now, c["daily_max"]):
                print("follow emails: the day's limit is reached; the rest wait for tomorrow")
                break
            count += 1 if _send(p, due, today, now) else 0
        except Exception as e:                       # one person's failure doesn't stop the rest
            print("follow emails: not sent:", uid, type(e).__name__, str(e)[:140])
    return count


def _send(profile: dict, due: list[dict], today: date, now: datetime) -> bool:
    """One person's email: claimed, built, sent. A failed one is given back (its place in the day's cap is not: a mail may have left)."""
    from . import alerts, lifecycle
    uid = profile["id"]
    keys = [_full_key({"r": x["region"], "s": x["symbol"]}, ev) for x in due for ev in x["events"]]
    if not _claim(uid, today, keys):
        _count(now, sent=-1)                         # nothing goes: the place taken a moment ago is given back
        return False
    try:
        stop = {f"{x['region']}:{x['symbol']}": alerts.unsubscribe_url(uid, f"{ONE}{x['region']}:{x['symbol']}") for x in due}
        subject, html, text = lifecycle.build(KIND, profile, {"companies": due, "stop": stop})
        html, text, headers = kit.finish(html, text, uid, CATEGORY)
        alerts.send_email(lifecycle.address(profile), subject, text, html=html, headers=headers)
    except Exception as e:
        _release(uid, today, keys)
        _count(now, sent=-1, errors=1)
        print("follow email failed:", type(e).__name__, str(e)[:140])
        return False
    _count(now, events=len(keys))
    return True


# ---------- the email ----------
ORDER = {"results": 0, "analysis": 1, "rating": 2, "action": 3, "holders": 4}
WORDS = {"results": "results", "analysis": "its analysis", "rating": "a credit rating action", "action": "a corporate action", "holders": "a holding change"}


def email(ctx: dict) -> tuple[str, str, str]:
    """(subject, html, text): a card for each company, its events in one order, each with its filing's link, and the link that stops it."""
    cos = [x for x in ctx.get("companies") or [] if isinstance(x, dict) and x.get("events")]
    if not cos:
        raise ValueError("Nothing new for the companies followed.")
    stop = ctx.get("stop") or {}
    blocks = []
    for x in cos:
        evs = sorted(x["events"], key=lambda e: (ORDER.get(e["kind"], 9), str(e.get("on") or "")))
        trades = [e for e in evs if e.get("deal")]
        shown = [e for e in evs if not e.get("deal")] + trades[:DEALS_SHOWN]
        rows = [kit.Row(e["title"], lines=(*[str(t) for t in e.get("lines") or [] if t], *([(e["link"], e["url"])] if e.get("url") else []))) for e in shown]
        if len(trades) > DEALS_SHOWN:
            n = len(trades) - DEALS_SHOWN
            rows.append(kit.Row(f"{n} more disclosure{'' if n == 1 else 's'} of trades", lines=(("All of them", _page(x["region"], x["symbol"], "deals")),)))
        blocks.append(kit.card(f"{x['name']} ({x['symbol']})", rows, links=[(f"{x['symbol']} on StratLab", _page(x["region"], x["symbol"])),
                                                                             (f"Stop emails about {x['symbol']}", stop.get(f"{x['region']}:{x['symbol']}"))]))
    if len(cos) == 1:
        kinds = [WORDS[k] for k in sorted({e["kind"] for e in cos[0]["events"]}, key=lambda k: ORDER.get(k, 9)) if k in WORDS]
        subject = f"{cos[0]['name']}: {' and '.join([', '.join(kinds[:-1]), kinds[-1]] if len(kinds) > 1 else kinds)}"
        summary = f"What {cos[0]['name']} filed, and what changed in its stored figures."
    else:
        subject = f"New filings from {len(cos)} companies you follow"
        from .theme_engine.narrative.text import short_name
        names = [short_name(str(x["name"])) or x["symbol"] for x in cos]
        summary = "What they filed, and what changed in their stored figures: " + ", ".join(names[:-1]) + f" and {names[-1]}."
    footer = kit.Footer(why="You get this because you pressed Follow on these companies. One email a morning at most, only when something is new.",
                        unsubscribe="Stop all follow emails", legal=LEGAL, manage=kit.MANAGE_FOLLOWS)
    html, text = kit.render(subject, blocks, footer, label="Following", date=kit.today_label(), summary=summary,
                            cta=("Open the company page", f"/research/{cos[0]['region']}/{cos[0]['symbol']}") if len(cos) == 1 else ("See what you follow", kit.MANAGE_FOLLOWS),
                            subject=subject)
    return subject, html, text


def sample(now: datetime | None = None) -> dict:
    """Made-up details for Admin's preview and test send."""
    from . import alerts
    today = _india_day(_now(now))
    y = (today - timedelta(days=1)).isoformat()
    pdf = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/sample.pdf"
    tcs = [_event(f"res:{y}", "results", y, "Results filed", url=pdf, link="Read the results filing",
                  lines=["Revenue: ₹65,799 cr in Sep 2026, against ₹64,259 cr in Sep 2025 (▲ 2.4%)", "Net profit: ₹12,075 cr in Sep 2026, against ₹11,909 cr in Sep 2025 (▲ 1.4%)"]),
           _event("act:s", "action", None, "Interim dividend ₹11 a share", url=_page("IN", "TCS", "corporate-actions"), link="Its corporate actions",
                  lines=[f"Ex-date {kit.fmt_date(today + timedelta(days=9), weekday=True)}, also the record date. As the company announced it."])]
    steel = [_event(f"rate:{y}", "rating", y, "Credit rating: CARE upgraded to CARE AA+", url=pdf, lines=["Long-term bank facilities, was CARE AA"]),
             _event("deal:s", "holders", y, f"Insider trade: Promoter A Holdings Ltd bought 1,00,000 shares on the open market (₹1.4 crore) on {kit.fmt_date(y)}", url=pdf,
                    link="The disclosure", deal=True)]
    link = f"{alerts.email_link_base()}/unsubscribe?t={kit.PREVIEW_TOKEN}"
    return {"companies": [{"region": "IN", "symbol": "TCS", "name": "Tata Consultancy Services", "events": tcs},
                          {"region": "IN", "symbol": "TATASTEEL", "name": "Tata Steel", "events": steel}],
            "stop": {"IN:TCS": link, "IN:TATASTEEL": link}}


# ---------- Admin ----------
def admin_view(now: datetime | None = None) -> dict:
    """The switch and the cap, how many people follow how many companies, and each day's counts. No person and no person's list."""
    from . import alerts
    people = follows = paused = 0
    cos: set[str] = set()
    for _, raw in db.all_settings_with_prefix(KEY):
        row = db.json_value(raw, {})
        items = _items(row) if isinstance(row, dict) else []
        if not items:
            continue
        if row.get("paused"):
            paused += 1
            continue
        people += 1
        follows += len(items)
        cos |= {f"{i['r']}:{i['s']}" for i in items}
    stats = db.json_value(db.get_setting(STATS), {})
    keys = ("sent", "events", "errors", "unsub", "followed")
    days = [{"day": d, **{k: int((stats[d] or {}).get(k) or 0) for k in keys}} for d in sorted(stats, reverse=True) if isinstance(stats[d], dict)]
    day = _india_day(_now(now)).isoformat()
    cut = (_india_day(_now(now)) - timedelta(days=29)).isoformat()
    return {"settings": conf(), "ceiling": DAILY_CEILING, "email_ready": alerts.email_ready(), "limits": limits(),
            "followers": people, "follows": follows, "companies": len(cos), "paused": paused,
            "today": next((d for d in days if d["day"] == day), {"day": day, **{k: 0 for k in keys}}),
            "month": {k: sum(d[k] for d in days if d["day"] >= cut) for k in keys}, "days": days[:14]}
