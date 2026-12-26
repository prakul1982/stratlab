"""A 7-day Pro trial for new accounts, no card (owner, 2 Dec, through the coordinator: "every new account created from now on gets Pro
features for 7 days, then drops to Free unless it pays").

- Who: an account made at or after the moment this was switched on (FROM: written once, when the server first starts with this code, so
  accounts made before it never get one), started at its first request within its first day. Not when it already pays.
- How long: TRIAL_DAYS from the account's creation.
- What it gives: plans.access_plan answers "pro" while it runs and the account pays for nothing (the launch offer and the site owner
  aside). It never touches the stored plan, the subscription or billing, so the founding offer's count of paying customers
  (offers._paying_ids: payments and live subscriptions) never counts a trial, and Admin's paying counts don't either.
- The end: at the end the account is on Free again: its notebooks, backtests, watchlist and the rest stay; what only Pro has is locked
  as for any Free account (every lock reads access_plan). Paying during the trial ends it at once (billing.activate calls end()).
- One trial per person: the trial is keyed on the sign-in email as the mailbox it reaches (no +tag, Gmail's dots ignored: referrals'
  rule). Google sign-in gives the account the Google account's address, so an account deleted and made again with the same Google
  account or the same email address finds the mailbox already used and gets no trial.

Kept in app_settings:
  protrial:from            -> when the trial was switched on (ISO)
  protrial:<uid>           -> {"until", "at", "mailbox"; "ended": why, "ended_at"} for an account that had one
  protrialmail:<mailbox>   -> the account the mailbox's one trial went to"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db

TRIAL_DAYS = 7
FROM = "protrial:from"
ROW = "protrial:"
MAIL = "protrialmail:"
NEW_FOR = timedelta(days=1)          # the trial starts at a request in the account's first day
TTL = 30.0                           # the rows are read again from the database after this many seconds

_rows: dict = {"read_at": -1e9, "rows": {}}
_from: dict = {"read_at": -1e9, "at": None}
_looked: set[str] = set()            # accounts already looked at for a start (given one or not due): not read again here
_lock = threading.Lock()


def _dt(v) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def forget() -> None:
    """Drop the copies (after a change, and between tests)."""
    _rows.update(read_at=-1e9, rows={})
    _from.update(read_at=-1e9, at=None)
    _looked.clear()


def mark_start(now: datetime | None = None) -> datetime | None:
    """Switch the trial on, once: accounts made from now on get it. A later start leaves the first mark."""
    now = now or datetime.now(timezone.utc)
    try:
        db.update_setting(FROM, lambda raw: None if raw else now.isoformat(timespec="seconds"))
    except Exception as e:
        print("pro trial: start not marked:", str(e)[:120])
        return None
    _from.update(read_at=-1e9)
    return started_at()


def started_at() -> datetime | None:
    """When the trial was switched on, or None (not yet: no account gets one)."""
    if _from["at"] is None and time.monotonic() - _from["read_at"] > TTL:
        try:
            _from["at"] = _dt(db.get_setting(FROM))
        except Exception:
            pass
        _from["read_at"] = time.monotonic()
    return _from["at"]


def rows() -> dict[str, dict]:
    """{uid: trial record} for every account that had a trial; read every TTL seconds (a short list: new accounts only)."""
    if time.monotonic() - _rows["read_at"] > TTL:
        try:
            got = {}
            for k, v in db.all_settings_with_prefix(ROW):
                if k == FROM:
                    continue
                r = db.json_value(v, {})
                if r.get("until"):
                    got[k[len(ROW):]] = r
            _rows["rows"] = got
        except Exception:
            pass                     # the last copy, if the database blips
        _rows["read_at"] = time.monotonic()
    return _rows["rows"]


def row(uid: str | None) -> dict | None:
    return rows().get(uid or "")


def until(profile: dict, now: datetime | None = None) -> datetime | None:
    """When the account's running trial ends, or None when it has none running (never had one, ended by a payment, or over)."""
    r = row(profile.get("id"))
    if not r or r.get("ended"):
        return None
    end = _dt(r.get("until"))
    return end if end and (now or datetime.now(timezone.utc)) < end else None


def mailbox(email: str | None) -> str:
    from .referrals import _mailbox
    return _mailbox(email)


def maybe_start(profile: dict, now: datetime | None = None) -> str | None:
    """Start the trial of a new account (at a request in its first day): "started", or why not ("used": its mailbox had one), or None
    when it isn't due (an older account, one made before the trial was switched on, one that pays, no address)."""
    from .plans import effective_plan
    now = now or datetime.now(timezone.utc)
    uid = profile.get("id")
    if not uid or uid in _looked:
        return None
    made = _dt(profile.get("created_at"))
    if made is None or now - made > NEW_FOR:
        _looked.add(uid)
        return None
    start = started_at()
    if start is None or made < start:
        _looked.add(uid)
        return None
    if row(uid) or effective_plan(profile, now) != "free":
        _looked.add(uid)
        return None
    box = mailbox(profile.get("email"))
    if not box:
        _looked.add(uid)
        return None
    with _lock:
        if len(_looked) > 50000:
            _looked.clear()
        _looked.add(uid)
        if db.get_setting(ROW + uid):
            return None
        won = []

        def claim(raw):
            won.clear()
            if raw:
                return None
            won.append(1)
            return uid
        db.update_setting(MAIL + box, claim)        # a compare-and-set: one trial per mailbox, whatever the container
        if not won and db.get_setting(MAIL + box) != uid:
            return "used"
        end = made + timedelta(days=TRIAL_DAYS)
        db.set_setting(ROW + uid, json.dumps({"until": end.isoformat(timespec="seconds"), "at": now.isoformat(timespec="seconds"), "mailbox": box}))
    _rows.update(read_at=-1e9)
    return "started"


def safe_start(profile: dict) -> None:
    try:
        maybe_start(profile)
    except Exception as e:                           # a trial is a bonus: a fault here never stops the request
        print("pro trial: not started:", str(e)[:160])


def end(uid: str, why: str = "paid", now: datetime | None = None) -> bool:
    """End a running trial now (the account paid): its plan is the paid one from here, and the trial is said to be over. True when one
    was ended."""
    now = now or datetime.now(timezone.utc)
    got = []

    def stop(raw):
        got.clear()
        r = db.json_value(raw, {})
        if not r.get("until") or r.get("ended"):
            return None
        got.append(1)
        return json.dumps({**r, "ended": why, "ended_at": now.isoformat(timespec="seconds")})
    db.update_setting(ROW + uid, stop)
    _rows.update(read_at=-1e9)
    return bool(got)


def public(profile: dict, now: datetime | None = None) -> dict | None:
    """For /me: the running trial's end and its whole days left (the last day counts as one), or None."""
    now = now or datetime.now(timezone.utc)
    end_at = until(profile, now)
    if not end_at:
        return None
    left = max(1, -int(-(end_at - now).total_seconds() // 86400))
    return {"until": end_at.isoformat(), "days_left": left, "days": TRIAL_DAYS}


def admin_note(uid: str, now: datetime | None = None) -> dict | None:
    """For Admin → People → Users: the trial's end, and whether it runs, ended by a payment, or is over."""
    r = row(uid)
    if not r:
        return None
    end_at = _dt(r.get("until"))
    state = "paid" if r.get("ended") else "running" if end_at and (now or datetime.now(timezone.utc)) < end_at else "over"
    return {"until": r.get("until"), "state": state}
