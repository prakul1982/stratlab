"""Hands-free growth loops (auto105, owner 2 Dec: "customers now", "i dont have time to do it manually"). Each loop runs inside a request
or an existing daily job: nothing here starts a thread or a loop of its own (Railway $20/month).

1. A visitor's guest test, saved after sign-in (guest_try.py runs it; main.py's POST /guest/save keeps it once per account, here
   `claim_guest_save`): the visitor's pick goes through the sign-in in the page to come back to (/new?guest=<idea>~<instrument>), and
   only a signed-in account's call saves anything.
2. Visits that came from a shared link (/r/, /v/ ?from=share): counted per day, people only (link-preview robots left out), kept 60 days
   in one row (SHARE_VISITS).
3. The invite bonus: when a friend who joined through someone's invite link runs their first backtest, both get BONUS more backtests that
   month (plans._limit adds them). Once per invited account, from the referral record referrals.record keeps (a new account, not the
   inviter's own mailbox, counted once); the inviter's bonuses capped at MONTH_CAP a month; an invite the admin must review (more than 5
   sign-ups through one link in a day, invite_rewards) or turned down gives none. The free months of invite_rewards.py are unchanged.
4. Flags the owner turns on in Admin → Emails and posts → Growth and sign-up emails (FLAGS): the lifecycle emails' new wording and their two new emails
   (lifecycle.py, off until he approves the words: "no mail without my OK"), and the weekly theme articles in search (weekly_article.py,
   noindex until he approves the format).

Kept in app_settings:
  growth:flags            -> {"emails": bool, "weekly_index": bool}
  growth:sharevisits      -> {India date: {"r": n, "v": n}}
  btbonus:<uid>           -> {India month "2026-12": extra backtests that month}
  invbonus:<newcomer uid> -> {"by", "at", "month", "referrer": "given" | "capped"}
  invbonus:month:<uid>    -> {India month: bonuses the inviter got that month}
  guestsave:<uid>         -> {"at", "idea", "instrument", "notebook"}, once per account"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from . import db
from .plans import IST

FLAGS = "growth:flags"
FLAG_NAMES = ("emails", "weekly_index")
SHARE_VISITS = "growth:sharevisits"
VISIT_DAYS = 60
BONUS = 5                            # backtests each side gets for a friend's first backtest
MONTH_CAP = 5                        # the inviter's bonuses a month
FIRST_WITHIN = timedelta(days=30)    # the friend's first backtest counts this long after joining
BONUS_KEY = "btbonus:"
INV = "invbonus:"
INV_MONTH = "invbonus:month:"
GUEST = "guestsave:"

# link-preview fetchers and crawlers: a pasted link is fetched by WhatsApp, X and the rest before anyone opens it
ROBOT = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|facebookcatalog|whatsapp|telegram|skype|discord|slack|linkedin|embedly|"
                   r"preview|headless|python|curl|wget|httpx|okhttp|go-http|java/", re.I)

_no_bonus: set[str] = set()          # accounts already looked at for the invite bonus (none due, or given): never read again here


def month(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(IST).strftime("%Y-%m")


def _day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(IST).date().isoformat()


# ---------- flags ----------
def flags() -> dict:
    """The owner's switches, all off until he turns them on."""
    try:
        v = db.json_value(db.get_setting(FLAGS), {})
    except Exception:
        v = {}
    # rel114: a switch named in GROWTH_ON is on unless Admin stored it off; one Admin set either way wins
    from .config import settings
    preset = {x.strip() for x in (settings.GROWTH_ON or "").split(",") if x.strip()}
    return {k: v.get(k) is True or (k not in v and k in preset) for k in FLAG_NAMES}


def on(name: str) -> bool:
    return flags().get(name, False)


def set_flag(name: str, value: bool) -> dict:
    if name not in FLAG_NAMES:
        raise ValueError(name)
    db.update_setting(FLAGS, lambda raw: json.dumps({**db.json_value(raw, {}), name: bool(value)}))
    return flags()


# ---------- visits from shared links ----------
def robot(user_agent: str | None) -> bool:
    return not user_agent or bool(ROBOT.search(user_agent))


def count_share_visit(kind: str, user_agent: str | None, now: datetime | None = None) -> bool:
    """One person's visit to a shared link (kind "r": a theme or deep dive, "v": a backtest verdict) that came with ?from=share. Robots are
    not counted. True when counted."""
    if kind not in ("r", "v") or robot(user_agent):
        return False
    day = _day(now)
    keep = (datetime.fromisoformat(day) - timedelta(days=VISIT_DAYS)).date().isoformat()

    def add(raw):
        have = {d: v for d, v in db.json_value(raw, {}).items() if isinstance(v, dict) and d >= keep}
        row = have.get(day) or {}
        row[kind] = int(row.get(kind) or 0) + 1
        have[day] = row
        return json.dumps(have)
    try:
        db.update_setting(SHARE_VISITS, add)
    except Exception as e:                   # a count must never stop the page
        print("share visit not counted:", str(e)[:120])
        return False
    return True


def share_visits(days: int = 30, now: datetime | None = None) -> dict:
    """{"days": [[date, r, v], ...] newest first, "r": total, "v": total} over the last `days` days."""
    rows = db.json_value(db.get_setting(SHARE_VISITS), {})
    since = (datetime.fromisoformat(_day(now)) - timedelta(days=days - 1)).date().isoformat()
    out = sorted(((d, int(v.get("r") or 0), int(v.get("v") or 0)) for d, v in rows.items() if isinstance(v, dict) and d >= since), reverse=True)
    return {"days": [list(x) for x in out], "r": sum(x[1] for x in out), "v": sum(x[2] for x in out)}


# ---------- the invite bonus ----------
def bonus(uid: str | None, now: datetime | None = None) -> int:
    """Extra backtests this account has this month from invites."""
    if not uid:
        return 0
    try:
        return int(db.json_value(db.get_setting(BONUS_KEY + uid), {}).get(month(now)) or 0)
    except (TypeError, ValueError):
        return 0
    except Exception:
        return 0


def _add_bonus(uid: str, n: int, now: datetime) -> None:
    m = month(now)

    def add(raw):
        have = db.json_value(raw, {})
        have = {k: v for k, v in have.items() if k >= (now.astimezone(IST) - timedelta(days=95)).strftime("%Y-%m")}
        have[m] = int(have.get(m) or 0) + n
        return json.dumps(have)
    db.update_setting(BONUS_KEY + uid, add)


def _joined_at(uid: str) -> datetime | None:
    try:
        at = db.json_value(db.get_setting(f"ref:by:{uid}"), {}).get("at")
        t = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def on_backtest(profile: dict, now: datetime | None = None) -> str | None:
    """After an account's counted backtest: the invite bonus when this is an invited friend's first. Returns what happened ("given",
    "capped": the friend got theirs and the inviter was at the month's cap), or None when nothing was due."""
    from . import invite_rewards, referrals
    now = now or datetime.now(timezone.utc)
    uid = profile.get("id")
    if not uid or uid in _no_bonus:
        return None
    if len(_no_bonus) > 50000:                   # bounded: a forgotten account is just read once more
        _no_bonus.clear()
    by = referrals.referred_by(uid)
    if not by or db.get_setting(INV + uid):
        _no_bonus.add(uid)
        return None
    joined = _joined_at(uid)
    if joined is None or now - joined > FIRST_WITHIN:
        _no_bonus.add(uid)
        return None
    r = invite_rewards.row(uid) or {}
    if r.get("status") in ("review", "same_person", "rejected"):      # left until the admin decides (not remembered as done)
        return None
    won = []

    def claim(raw):
        won.clear()
        if raw:
            return None
        won.append(1)
        return json.dumps({"by": by, "at": now.isoformat(timespec="seconds"), "month": month(now), "referrer": "pending"})
    db.update_setting(INV + uid, claim)          # a compare-and-set: two containers or two runs can't both give it
    _no_bonus.add(uid)
    if not won:
        return None
    _add_bonus(uid, BONUS, now)
    m, got = month(now), []

    def count(raw):
        got.clear()
        have = db.json_value(raw, {})
        n = int(have.get(m) or 0)
        if n >= MONTH_CAP:
            return None
        got.append(1)
        return json.dumps({**{k: v for k, v in have.items() if k >= m[:4]}, m: n + 1})
    db.update_setting(INV_MONTH + by, count)
    if got:
        _add_bonus(by, BONUS, now)
    result = "given" if got else "capped"
    db.update_setting(INV + uid, lambda raw: json.dumps({**db.json_value(raw, {}), "referrer": result}))
    return result


def safe_on_backtest(profile: dict) -> None:
    try:
        on_backtest(profile)
    except Exception as e:                      # a bonus going wrong must never fail the backtest
        print("invite bonus failed:", str(e)[:160])


def bonuses_of(uid: str, now: datetime | None = None) -> dict:
    """For the Invite page: this month's extra backtests, and how many of the inviter's MONTH_CAP bonuses are used."""
    m = month(now)
    used = int(db.json_value(db.get_setting(INV_MONTH + uid), {}).get(m) or 0)
    return {"bonus": BONUS, "bonus_cap": MONTH_CAP, "bonus_used": used, "bonus_this_month": bonus(uid, now)}


# ---------- a guest's test, kept once per account ----------
def claim_guest_save(uid: str, idea: str, instrument: str, now: datetime | None = None) -> bool:
    """True when this account hasn't saved a guest test before (and now has the claim); False when it has."""
    now = now or datetime.now(timezone.utc)
    won = []

    def claim(raw):
        won.clear()
        if raw:
            return None
        won.append(1)
        return json.dumps({"at": now.isoformat(timespec="seconds"), "idea": idea, "instrument": instrument})
    db.update_setting(GUEST + uid, claim)
    return bool(won)


def guest_saved(uid: str, notebook: str) -> None:
    db.update_setting(GUEST + uid, lambda raw: json.dumps({**db.json_value(raw, {}), "notebook": notebook}))


def release_guest_save(uid: str) -> None:
    db.delete_setting(GUEST + uid)


# ---------- Admin ----------
def admin_view(now: datetime | None = None) -> dict:
    """Admin → Emails and posts → Growth and sign-up emails: the switches, invites, the invite bonus, guest tests saved and visits from shared links."""
    from . import referrals
    now = now or datetime.now(timezone.utc)
    m = month(now)
    joined = referrals.counts()
    this_month = 0
    for uid in joined:
        this_month += sum(1 for r in referrals.joined(uid) if isinstance(r, dict) and str(r.get("at") or "")[:7] == m)
    bonus_rows = [db.json_value(v, {}) for k, v in db.all_settings_with_prefix(INV) if not k.startswith(INV_MONTH)]
    given = [r for r in bonus_rows if r.get("month") == m]
    guests = [db.json_value(v, {}) for _, v in db.all_settings_with_prefix(GUEST)]
    inviters = [int(db.json_value(v, {}).get(m) or 0) for _, v in db.all_settings_with_prefix(INV_MONTH)]
    top = sorted(({"id": uid, "joined": n} for uid, n in joined.items()), key=lambda r: -r["joined"])[:10]
    return {"flags": flags(), "month": m,
            "invites": {"inviters": len(joined), "joined": sum(joined.values()), "joined_this_month": this_month, "top": top},
            "bonus": {"size": BONUS, "cap": MONTH_CAP, "friends_this_month": len(given),
                      "inviters_capped": sum(1 for n in inviters if n >= MONTH_CAP), "ever": len(bonus_rows)},
            "guest_saves": {"ever": len(guests), "this_month": sum(1 for g in guests if str(g.get("at") or "")[:7] == m)},
            "share_visits": share_visits(30, now)}
