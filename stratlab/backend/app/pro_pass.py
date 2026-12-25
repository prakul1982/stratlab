"""A private link that gives Pro for a set time, no card (owner, 25 Dec: a custom link for one team, not the generic trial).

The link is any app address with ?pass=CODE; the app keeps the code until the person has signed in and sends it once (POST /me/pass).
The time is kept as the 7-day trial's is (pro_trial's row for the account), so plans.access_plan answers "pro", the menu and Account say
the days left, nothing is stored as a plan, and nothing counts it as paying. Unlike the trial, an older account can use a link too.

A link is set on the backend, in the PRO_LINKS variable (a code is secret, so it is never in the code base):
  {"<code>": {"label": who it is for, "days": Pro's days from first use, "seats": how many accounts, "ends": ISO, the last moment it can
              be used}}
Who used it is kept in the main database's app_settings: propass:<code> -> {"used": [account ids]}.
Taking a link out of the variable stops new uses; the accounts that used it keep their days."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from . import db, pro_trial
from .config import settings

KEY = "propass:"
CODE = re.compile(r"^[a-z0-9][a-z0-9-]{14,60}\Z")


def links() -> dict[str, dict]:
    """The links set in PRO_LINKS that can work: a code of the right shape, whole days and seats, and an end."""
    out = {}
    for code, p in db.json_value(settings.PRO_LINKS, {}).items():
        try:
            if CODE.match(code) and int(p["days"]) > 0 and int(p["seats"]) > 0 and pro_trial._dt(p["ends"]):
                out[code] = p
        except (KeyError, TypeError, ValueError):
            continue
    return out


def startup_line() -> str:
    """For the server's log: how many links are ready, never their codes."""
    n = len(links())
    return f"pro links: {n} ready" + ("" if n or not settings.PRO_LINKS else " (PRO_LINKS is set but holds no link that works)")


def redeem(profile: dict, code: str | None, now: datetime | None = None) -> dict:
    """Give the account the link's time. {"status": "given" | "already" | "paying" | "full" | "ended" | "bad_code", "until", "label"}."""
    from .plans import effective_plan
    now = now or datetime.now(timezone.utc)
    uid = profile.get("id")
    p = links().get(code or "")
    if not uid or not p:
        return {"status": "bad_code"}
    if effective_plan(profile, now) == "pro":
        return {"status": "paying"}
    out: dict = {"label": p.get("label") or ""}
    ends = pro_trial._dt(p["ends"])

    def claim(raw):
        used = db.json_value(raw, {}).get("used") or []
        if uid in used:
            out["status"] = "already"
        elif now >= ends:
            out["status"] = "ended"
        elif len(used) >= int(p["seats"]):
            out["status"] = "full"
        else:
            out["status"] = "given"
            return json.dumps({"used": used + [uid]})
        return None
    db.update_setting(KEY + code, claim)             # a compare-and-set: two people at once never share the last seat
    if out["status"] in ("given", "already"):
        out["until"] = _give(profile, code, int(p["days"]), now)
    return out


def _give(profile: dict, code: str, days: int, now: datetime) -> str:
    """Write the account's time once a code (a second try after a failed write completes it, and never lengthens it). Returns its end."""
    uid = profile["id"]

    def longer(raw):
        r = db.json_value(raw, {})
        if r.get("pass") == code:
            return None
        end = now + timedelta(days=days)
        had = None if r.get("ended") else pro_trial._dt(r.get("until"))
        return json.dumps({"until": max(end, had or end).isoformat(timespec="seconds"), "at": now.isoformat(timespec="seconds"),
                           "mailbox": pro_trial.mailbox(profile.get("email")), "pass": code})
    with pro_trial._lock:                            # the 7-day trial starting in the same moment never writes over it
        kept = db.update_setting(pro_trial.ROW + uid, longer)
    pro_trial._rows.update(read_at=-1e9)
    return db.json_value(kept, {}).get("until") or ""
