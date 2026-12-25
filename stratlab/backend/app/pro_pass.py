"""A private link that gives Pro for a set time, no card (owner, 25 Dec: a custom link for one team, not the generic trial).

The link is any app address with ?pass=CODE; the app keeps the code until the person has signed in and sends it once (POST /me/pass).
The time is kept as the 7-day trial's is (pro_trial's row for the account), so plans.access_plan answers "pro", the menu and Account say
the days left, nothing is stored as a plan, and nothing counts it as paying. Unlike the trial, an older account can use a link too.

Kept in app_settings (made by the owner; a code is never in the code base):
  propass:<code> -> {"label": who it is for, "days": Pro's days from first use, "seats": how many accounts, "ends": ISO, the last moment
                     it can be used, "used": [account ids]}
Removing the row stops new uses; the accounts that used it keep their days."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from . import db, pro_trial

KEY = "propass:"
CODE = re.compile(r"^[a-z0-9][a-z0-9-]{14,60}\Z")


def redeem(profile: dict, code: str | None, now: datetime | None = None) -> dict:
    """Give the account the link's time. {"status": "given" | "already" | "paying" | "full" | "ended" | "bad_code", "until", "label"}."""
    from .plans import effective_plan
    now = now or datetime.now(timezone.utc)
    uid = profile.get("id")
    if not uid or not CODE.match(code or ""):
        return {"status": "bad_code"}
    if effective_plan(profile, now) == "pro":
        return {"status": "paying"}
    out: dict = {}

    def claim(raw):
        out.clear()
        p = db.json_value(raw, {})
        if not p.get("days"):
            out["status"] = "bad_code"
            return None
        used = p.get("used") or []
        out.update(label=p.get("label") or "", days=int(p["days"]))
        ends = pro_trial._dt(p.get("ends"))
        if uid in used:
            out["status"] = "already"
        elif ends is None or now >= ends:
            out["status"] = "ended"
        elif len(used) >= int(p.get("seats") or 0):
            out["status"] = "full"
        else:
            out["status"] = "given"
            return json.dumps({**p, "used": used + [uid]})
        return None
    db.update_setting(KEY + code, claim)             # a compare-and-set: two people at once never share the last seat
    if out["status"] in ("given", "already"):
        out["until"] = _give(profile, code, out["days"], now)
    out.pop("days", None)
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
