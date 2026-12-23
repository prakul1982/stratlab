"""mail188: the company engine's two emails, sent through the lifecycle emails (lifecycle.py) exactly as its tips are: recorded per user
before the send (lifecycle:<uid>, so a re-run never sends twice), at most one tips email a person a day (lifecycle.GAP), only to people
who left tips and reminders on, in the hourly daytime sweep, previewed in Admin. Built from what the company engine already stores; this
module reads nothing live and starts no build.

1. "results_note": a company's results-day note (company_engine/changes.make_note, made in the theme re-check idle turn), to each person
   who watches or holds the company, as the results-day messages choose them (results.trackers: the watchlist and Indian holdings of
   everyone tracking something, plus anyone with only holdings) and who has not turned the results-day messages off (results.alerts_on).
   Once per person per company per results filing (key results_note:<region>:<symbol>:<filing day>), only while the note is "ok" and at
   most SEND_DAYS old, and only for a company on the engine's v2 mode (changes.latest_note returns nothing otherwise). Several companies'
   notes due the same day go in one email (at most NOTES_MAX; the rest the next day). The checks of the filings part follows
   COMPANY_FLAGS_AUDIENCE, as on the page.
2. "xray_weekly": the Portfolio X-ray's weekly summary (xray.weekly_summary of xray.flags_and_themes, cdeck4a), on Saturday (or Sunday when
   the daily cap took Saturday), once a week (key xray_weekly:<ISO week>), to each person with stored holdings. The checks part only for
   COMPANY_FLAGS_AUDIENCE, as on the X-ray tab. A week with nothing to say sends nothing.

Switches:
- each kind is ON unless Admin turned it off (POST /admin/lifecycle/<kind>/switch, kept in SWITCH) or LIFECYCLE_OFF names it (env, a
  comma list of kinds);
- a person turns one off from the one-click link in it (its own unsubscribe type, CATEGORY), or all of them with tips and reminders;
- at most DAILY_MAX of the two a day across the site, and none while Brevo says fewer than RESERVE sends are left today (the newsletters,
  alerts and receipts keep their room).
Facts only: the notes' and the summary's own lines, each ending "Not investment advice"; never what to trade."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from . import db
from . import email_kit as kit
from .plans import IST

KINDS = ("results_note", "xray_weekly")
CATEGORY = {"results_note": "results_notes", "xray_weekly": "xray_weekly"}          # the one-click unsubscribe type of each
NAMES = {"results_notes": "the results-day notes on your stocks", "xray_weekly": "the weekly Portfolio X-ray email"}
SWITCH = "lifecyclekinds:off"        # {"results_note": true} while Admin has that kind off
OPTOUT = "emailkinds:"               # emailkinds:<uid> -> {"uid", "results_note": false} once the person turned it off
DAY = "lifecyclekinds:day"           # {India date: emails of these kinds sent that day}
DAILY_MAX = 200                      # the two kinds' emails a day, across the site
RESERVE = 100                        # Brevo sends left today below which these wait for tomorrow
SEND_DAYS = 4                        # a results-day note older than this (its filing day) is not emailed
NOTES_MAX = 5                        # companies in one results-day email
WEEK_DAYS = (5, 6)                   # India weekdays the weekly X-ray goes (Saturday, then Sunday if Saturday's was capped)
WEEK_FROM_HOUR = 9
LEGAL = "From the companies' filings and StratLab's stored figures. Not investment advice."


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


# ---------- switches ----------
def _env_off() -> set[str]:
    from .config import settings
    return {x.strip() for x in (getattr(settings, "LIFECYCLE_OFF", "") or "").split(",") if x.strip()}


def kind_on(kind: str) -> bool:
    """The kind is sent: on unless Admin turned it off or LIFECYCLE_OFF names it. A switch that can't be read leaves it on (the default)."""
    if kind in _env_off():
        return False
    try:
        return db.json_value(db.get_setting(SWITCH), {}).get(kind) is not True
    except Exception:
        return True


def set_kind_on(kind: str, on: bool) -> dict:
    if kind not in KINDS:
        raise ValueError(kind)
    db.update_setting(SWITCH, lambda raw: json.dumps({**db.json_value(raw, {}), kind: not on}))
    return switches()


def switches() -> dict:
    return {k: kind_on(k) for k in KINDS}


def wants(uid: str, kind: str) -> bool:
    """The person has not turned this kind off (from its link). When the choice can't be read, not sent."""
    try:
        return db.json_value(db.get_setting(OPTOUT + uid), {}).get(kind) is not False
    except Exception:
        return False


def set_wants(uid: str, kind: str, on: bool) -> None:
    db.update_setting(OPTOUT + uid, lambda raw: json.dumps({**db.json_value(raw, {}), "uid": uid, kind: bool(on)}))


def offs(uid: str) -> list[str]:
    return [k for k in KINDS if not wants(uid, k)]


def unsubscribe(uid: str, what: str) -> None:
    """The one-click link of one kind (its CATEGORY)."""
    for kind, cat in CATEGORY.items():
        if cat == what:
            set_wants(uid, kind, False)


# ---------- the day's cap across the site ----------
def _india_day(now: datetime) -> str:
    return now.astimezone(IST).date().isoformat()


def room(now: datetime) -> bool:
    """Whether another email of these kinds may go today: under DAILY_MAX, and Brevo (when it is the service and says) has RESERVE left."""
    try:
        if int(db.json_value(db.get_setting(DAY), {}).get(_india_day(now)) or 0) >= DAILY_MAX:
            return False
    except Exception:
        return False
    return service_room()


def service_room() -> bool:
    """Whether the mail service has RESERVE sends left today, when it is Brevo and says so (the follow emails keep to it too: follow211)."""
    try:
        from . import alerts
        q = alerts.brevo_quota()
        if q and isinstance(q.get("left_today"), int) and q["left_today"] < RESERVE:
            return False
    except Exception:
        pass
    return True


def count(now: datetime) -> None:
    day = _india_day(now)
    db.update_setting(DAY, lambda raw: json.dumps({day: int(db.json_value(raw, {}).get(day) or 0) + 1}))


# ---------- who reads what ----------
def audience(profile: dict) -> str:
    """The reader's audience for the checks of the filings (COMPANY_FLAGS_AUDIENCE): "admin" for the site's admins, else the plan."""
    try:
        from . import admin, plans
        from .company_engine.docs.sections import assumes
        is_admin = admin.is_admin(profile) or admin.recorded_owner(profile)
        return assumes.audience_of({"plan": plans.plan_of(profile)}, is_admin)
    except Exception:
        return ""


def _kept() -> list[str]:
    """"IN:TCS" for each company with a published version (the ones a results-day note can be made for)."""
    from .company_engine import changes
    return changes.kept_companies()


def _note(region: str, symbol: str, aud: str) -> dict | None:
    """The company's latest results-day note as `aud` reads it; None off v2 (changes.latest_note)."""
    from .company_engine import changes
    return changes.latest_note(region, symbol, aud)


def _trackers(now: datetime) -> dict:
    """(region, symbol) -> people watching or holding it, as the results-day messages choose them, plus anyone with holdings only."""
    from . import holdings, results
    who = {k: list(v) for k, v in results.trackers(now=now).items()}
    seen = {u for v in who.values() for u in v}
    for key, raw in _holding_rows():
        uid = key[len(holdings.KEY):]
        if uid in seen:
            continue
        items = holdings.indian(holdings._parse(raw)["items"])          # holdings count like the watchlist (Indian stocks), as in My Stocks
        for i in items:
            who.setdefault(("IN", str(i["symbol"]).upper()), []).append(uid)
    return who


def _holding_rows() -> list[tuple[str, str]]:
    from . import holdings
    return [(k, v) for k, v in db.all_settings_with_prefix(holdings.KEY) if ":" not in k[len(holdings.KEY):]]


def _alerts_on(uid: str) -> bool:
    from . import results
    return results.alerts_on(uid)


def holders() -> set[str]:
    """People with stored holdings."""
    from . import holdings
    out = set()
    for k, raw in _holding_rows():
        if holdings._parse(raw)["items"]:
            out.add(k[len(holdings.KEY):])
    return out


def _view(profile: dict) -> dict:
    """The person's holdings as the X-ray tab values them (today's prices); at cost when prices can't be read."""
    from . import holdings, plans
    try:
        from . import main
        return main.holdings_view({**profile, "_plan": plans.plan_of(profile)})
    except Exception as e:
        print("weekly x-ray: prices not read, at cost:", str(e)[:120])
        return holdings.view(holdings.load(profile["id"])["items"], {}, {}, None)


def _part(view: dict, aud: str) -> dict | None:
    """The X-ray's themes, checks and cards for this reader (main.xray_flags_themes)."""
    from . import xray, public_themes
    from .company_engine import changes, flagsets
    return xray.flags_and_themes(view, public_themes.themes_of, flagsets.stored, changes.latest_card, aud, note_of=changes.latest_note)


# ---------- one sweep's work ----------
def _fresh(note: dict | None, today: date) -> bool:
    if not isinstance(note, dict) or note.get("state") != "ok" or not note.get("lines"):
        return False
    try:
        return 0 <= (today - date.fromisoformat(str(note.get("date"))[:10])).days <= SEND_DAYS
    except ValueError:
        return False


def note_key(region: str, symbol: str, day: str) -> str:
    return f"results_note:{region}:{symbol}:{day}"


def week_key(now: datetime) -> str:
    y, w, _ = now.astimezone(IST).isocalendar()
    return f"xray_weekly:{y}-W{w:02d}"


class Pass:
    """One hourly sweep's view of the two kinds: which companies have a note to send (read once), who tracks them (read only then), who
    has holdings (read only on the weekly days). `send(profile, record)` sends at most one email to that person."""
    _nothing: dict[str, str] = {}                    # uid -> the week whose X-ray had nothing to say (not worked out again that week)

    def __init__(self, now: datetime | None = None):
        self.now = _now(now)
        self.today = self.now.astimezone(IST).date()
        self.on = {k: kind_on(k) for k in KINDS}
        self._ready: list[tuple[str, str]] | None = None
        self._who: dict | None = None
        self._holders: set[str] | None = None
        self._notes: dict = {}

    # results-day notes
    def ready(self) -> list[tuple[str, str]]:
        """(region, symbol) of the companies whose latest note is "ok", on v2 and fresh enough to send."""
        if self._ready is None:
            self._ready = []
            if self.on["results_note"]:
                for label in _kept():
                    r, _, sym = str(label).partition(":")
                    if sym and _fresh(self.note(r, sym, ""), self.today):
                        self._ready.append((r, sym))
        return self._ready

    def note(self, r: str, sym: str, aud: str) -> dict | None:
        k = (r, sym, aud)
        if k not in self._notes:
            try:
                self._notes[k] = _note(r, sym, aud)
            except Exception as e:
                print("results note not read:", r, sym, str(e)[:120])
                self._notes[k] = None
        return self._notes[k]

    def who(self) -> dict:
        if self._who is None:
            try:
                self._who = _trackers(self.now)
            except Exception as e:
                print("results notes: who tracks what not read:", str(e)[:160])
                self._who = {}
        return self._who

    def results_for(self, profile: dict, record: dict) -> tuple[list[str], dict] | None:
        """(keys, ctx) of the results-day notes due for this person, newest first, at most NOTES_MAX; None when none."""
        from . import follow_mail, lifecycle
        uid = profile.get("id")
        if not self.ready() or not uid or not wants(uid, "results_note") or not _alerts_on(uid):
            return None
        mine = [(r, s) for r, s in self.ready() if uid in (self.who().get((r, s)) or [])
                and not follow_mail.covers(profile, r, s)]          # follow211: their follow email carries these results, once
        if not mine:
            return None
        aud = audience(profile)
        out = []
        for r, s in mine:
            n = self.note(r, s, aud)
            if not _fresh(n, self.today):
                continue
            key = note_key(r, s, str(n["date"])[:10])
            if key in record or lifecycle._capped(record, key):
                continue
            c = n.get("card") or {}
            out.append({"key": key, "region": r, "symbol": s, "name": c.get("name") or s, "note": n})
        if not out:
            return None
        out.sort(key=lambda x: (str(x["note"].get("date")), x["symbol"]), reverse=True)
        out = out[:NOTES_MAX]
        return [x["key"] for x in out], {"notes": out}

    # the weekly X-ray
    def holders(self) -> set[str]:
        if self._holders is None:
            local = self.now.astimezone(IST)
            if not self.on["xray_weekly"] or local.weekday() not in WEEK_DAYS or local.hour < WEEK_FROM_HOUR:
                self._holders = set()
            else:
                try:
                    self._holders = holders()
                except Exception as e:
                    print("weekly x-ray: holders not read:", str(e)[:160])
                    self._holders = set()
        return self._holders

    def xray_for(self, profile: dict, record: dict) -> tuple[str, dict] | None:
        from . import lifecycle, xray
        uid = profile.get("id")
        if not uid or uid not in self.holders() or not wants(uid, "xray_weekly"):
            return None
        key = week_key(self.now)
        if key in record or lifecycle._capped(record, key) or Pass._nothing.get(uid) == key:
            return None
        aud = audience(profile)
        part = _part(_view(profile), aud)
        summary = xray.weekly_summary(part or {}, self.today.isoformat())
        if not has_facts(part):
            if len(Pass._nothing) > 50000:
                Pass._nothing.clear()
            Pass._nothing[uid] = key
            return None
        return key, {"summary": summary, "audience": aud}

    def send(self, profile: dict, record: dict) -> bool:
        """At most one of the two kinds to this person now (the results-day notes first: they are dated), within the day's cap."""
        from . import lifecycle
        if lifecycle._recent_tip(record, self.now) or not lifecycle.address(profile):
            return False
        if not (self.on["results_note"] and self.ready()) and not (self.on["xray_weekly"] and self.holders()):
            return False
        if not room(self.now):
            return False
        try:
            got = self.results_for(profile, record)
        except Exception as e:
            print("results note email not made:", profile.get("id"), str(e)[:160])
            got = None
        if got and lifecycle.send_many(profile, "results_note", got[0], got[1], self.now):
            count(self.now)
            return True
        try:
            wk = self.xray_for(profile, record)
        except Exception as e:
            print("weekly x-ray email not made:", profile.get("id"), str(e)[:160])
            wk = None
        if wk and lifecycle.send(profile, "xray_weekly", wk[0], wk[1], self.now):
            count(self.now)
            return True
        return False


def has_facts(part: dict | None) -> bool:
    p = part or {}
    return bool(((p.get("themes") or {}).get("themes")) or ((p.get("flags") or {}).get("decks"))
                or ((p.get("changes") or {}).get("cards")))


# ---------- the emails ----------
def _footer(kind: str, why: str) -> kit.Footer:
    words = {"results_note": "Turn off results-day notes", "xray_weekly": "Turn off the weekly X-ray email"}[kind]
    return kit.Footer(why=why, unsubscribe=words, legal=LEGAL, manage=kit.MANAGE_TIPS)


def _company_block(x: dict, own_link: bool = True) -> list:
    from .theme_engine.docs import fmt
    n = x["note"]
    c = n.get("card") or {}
    rows = [kit.Row(str(line)) for line in n.get("lines") or [] if line]
    s = (c.get("summary") or {}).get("text") if isinstance(c.get("summary"), dict) else None
    f = n.get("filing") if isinstance(n.get("filing"), dict) else (c.get("filing") or {})
    if f.get("url"):
        rows.append(kit.Row("Read the results filing", url=kit.safe_url(f["url"]),
                            sub=f"Filed {fmt.day(f['date'])}" if f.get("date") else None))
    if own_link:                                 # one company: the button is its page
        rows.append(kit.Row(f"{x['symbol']} on StratLab", url=kit.site(f"/research/{x['region']}/{x['symbol']}")))
    since = fmt.day(c["since"]) if c.get("since") else None
    foot = (f"Compared with its deck of {since}." if since else None)
    out = [kit.card(f"{x['name']} ({x['symbol']})", rows, foot=foot)]
    if s:
        out.insert(0, kit.note(f"{x['name']} in short (written by AI from the facts below; it states no figure): {s}"))
    return out


def results_email(ctx: dict) -> tuple[str, str, str]:
    notes = [x for x in ctx.get("notes") or [] if isinstance(x, dict) and x.get("note")]
    if not notes:
        raise ValueError("No results-day note to send.")
    one = len(notes) == 1
    if one:
        x = notes[0]
        subject = f"{x['name']} results: what changed since the last deck"
        summary = (f"{x['name']} filed its results. Here is what changed since its last deck, as filed and stored.")
        cta = ("Open the company page", f"/research/{x['region']}/{x['symbol']}")
        why = f"You get this because {x['symbol']} is on your watchlist or in your holdings."
    else:
        subject = f"Results-day notes for {len(notes)} of your stocks"
        summary = ("These companies filed their results. Here is what changed for each since its last deck, as filed and stored: "
                   + ", ".join(x["symbol"] for x in notes) + ".")
        cta = ("Open your watchlist", "/research/watchlist")
        why = "You get this because these companies are on your watchlist or in your holdings."
    blocks = [b for x in notes for b in _company_block(x, own_link=not one)]
    html, text = kit.render(subject, blocks, _footer("results_note", why), label="Results-day note", date=kit.today_label(),
                            summary=summary, cta=cta, subject=subject)
    return subject, html, text


def xray_email(ctx: dict) -> tuple[str, str, str]:
    s = ctx.get("summary") or {}
    lines = [str(x) for x in s.get("lines") or [] if x]
    facts = [x for x in lines if "not investment advice" not in x.lower()]
    if not facts:
        raise ValueError("Nothing to send in the weekly X-ray.")
    subject = s.get("subject") or "Your holdings this week"
    blocks = [kit.heading(x[:-1]) if x.endswith(":") else kit.para(x) for x in facts[1:]]
    html, text = kit.render("Your holdings this week", blocks,
                            _footer("xray_weekly", "You get this because you keep your holdings in StratLab."),
                            label="Portfolio X-ray", date=kit.today_label(), summary=facts[0], cta=("Open the X-ray", "/holdings?tab=xray"),
                            subject=subject)
    return subject, html, text


def build(kind: str, ctx: dict) -> tuple[str, str, str]:
    return results_email(ctx) if kind == "results_note" else xray_email(ctx)


# ---------- made-up samples for Admin's preview and test send ----------
def sample(kind: str, now: datetime | None = None) -> dict:
    now = _now(now)
    day = now.astimezone(IST).date()
    if kind == "results_note":
        filed = (day - timedelta(days=1)).isoformat()
        card = {"schema": "company-changes/1", "region": "IN", "symbol": "TCS", "name": "Tata Consultancy Services", "kind": "results_day",
                "date": filed, "since": (day - timedelta(days=45)).isoformat(), "summary": None,
                "filing": {"date": filed, "title": "Financial results", "url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/sample.pdf"}}
        note = {"schema": "company-results-note/1", "date": filed, "state": "ok", "filing": card["filing"], "card": card,
                "lines": ["Sales: ₹65,799 cr in Sep 2026 (+3.7% on Jun 2026; +2.4% on Sep 2025)",
                          "Net profit: ₹12,075 cr in Sep 2026 (+5.1% on Jun 2026; +1.4% on Sep 2025)",
                          "Operating margin: 26.5% in Sep 2026 (+0.6 pts on Jun 2026; +0.5 pts on Sep 2025)",
                          "Promise met: Margin band of 26-28% (said on 10 Jul 2026)",
                          "Foreign institutions holding: 12.0% in Jun 2026 to 11.4% in Sep 2026 (−0.6 pts)"]}
        return {"notes": [{"key": note_key("IN", "TCS", filed), "region": "IN", "symbol": "TCS", "name": card["name"], "note": note}]}
    from . import xray
    part = {"themes": {"themes": [{"theme": "IT services", "pct": 61.5}, {"theme": "Cement", "pct": 12.3}], "none": {"pct": 26.2}},
            "flags": None,
            "changes": {"cards": [{"name": "Tata Consultancy Services", "date": (day - timedelta(days=1)).isoformat(),
                                   "lines": ["Sales: ₹65,799 cr in Sep 2026 (+3.7% on Jun 2026)",
                                             "Net profit: ₹12,075 cr in Sep 2026 (+5.1% on Jun 2026)"]}]}}
    return {"summary": xray.weekly_summary(part, day.isoformat()), "audience": ""}
