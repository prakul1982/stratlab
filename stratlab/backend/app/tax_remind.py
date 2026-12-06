"""remind145 (owner, 6 Dec: "yes build the email reminder"): advance tax reminders for a visitor who isn't signed in, asked for on the
advance tax page (/tax/advance-tax). An ad visitor who isn't ready to sign up can leave an address and hear before each due date.

Consent, twice: the form's box must be ticked (never ticked for them), and nothing but one confirmation email goes out until the link in it is
pressed on its page (a button, so a mail scanner opening the link confirms nothing). Then the same reminders a signed-in person gets, from the
same daily job (money_advance_tax.Job.tick): 7 days and 1 day before each due date, each with a one-click unsubscribe. An address is never
told whether it was already on the list.

Bounded: one setting per address (KEY + an id that is a salted hash of the address), at most MAX_LIST of them; a confirmation at most once a
day per address; PER_ADDRESS_PER_HOUR asks from one network address and SITE_PER_HOUR from everyone, held in memory for the hour."""
import hashlib
import hmac
import json
import re
import threading
from datetime import datetime, timezone

from . import db

KEY = "taxremind:"                 # taxremind:<id> = {"email", "state": "pending" | "on" | "off", "at", "confirm_at", "on_at"}
CONFIRM = "tax_remind_confirm"     # mail_tokens purpose (expires: mail_tokens.EXPIRES)
UNSUB = "tax_remind"               # the unsubscribe link's "what"
NAME = "the advance tax reminders"
MAX_LIST = 5000
CONFIRM_EVERY = 24 * 3600
PER_ADDRESS_PER_HOUR = 3
SITE_PER_HOUR = 60
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s.]{1,63}(\.[^@\s.]{1,63})+$")

_lock = threading.Lock()
_hour = {"h": "", "by": {}, "all": 0}


class Refused(Exception):
    """A request that can't be taken: (status, code, message) for the route to answer with."""
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _secret() -> bytes:
    from . import mail_tokens
    return mail_tokens._secret()


def visitor_id(email: str) -> str:
    """"v:" and a salted hash of the address: the id its setting, its run marks and its links carry (the address itself only in the row)."""
    return "v:" + hmac.new(_secret(), clean(email).encode(), hashlib.sha256).hexdigest()[:24]


def clean(email: str) -> str:
    return str(email or "").strip().lower()


def valid(email: str) -> bool:
    e = clean(email)
    return len(e) <= 254 and bool(EMAIL.match(e))


def _row(vid: str) -> dict:
    got = db.json_value(db.get_setting(KEY + vid[2:]), {}) if vid.startswith("v:") else {}
    return got if isinstance(got, dict) else {}


def _put(vid: str, row: dict) -> None:
    db.set_setting(KEY + vid[2:], json.dumps(row))


def _count(who: str, now: datetime) -> None:
    hour = now.strftime("%Y-%m-%dT%H")
    with _lock:
        if _hour["h"] != hour:
            _hour.update(h=hour, by={}, all=0)
        if _hour["by"].get(who, 0) >= PER_ADDRESS_PER_HOUR:
            raise Refused(429, "remind_limit", "That's a few tries in an hour. Try again a little later.")
        if _hour["all"] >= SITE_PER_HOUR:
            raise Refused(503, "remind_busy", "Lots of people are asking right now. Try again in a few minutes.")
        _hour["by"][who] = _hour["by"].get(who, 0) + 1
        _hour["all"] += 1


def _who(address: str) -> str:
    return hmac.new(_secret(), str(address or "").encode(), hashlib.sha256).hexdigest()[:16]


def ask(email: str, consent: bool, address: str, send, now: datetime | None = None) -> dict:
    """A visitor's request from the form. `send(to, subject, text, html, headers)` sends the confirmation. The answer never says whether
    the address was already on the list: {"sent": True} whenever the request is taken."""
    now = now or datetime.now(timezone.utc)
    if not consent:
        raise Refused(400, "consent_needed", "Tick the box to say you want these emails.")
    if not valid(email):
        raise Refused(400, "bad_email", "That doesn't look like an email address.")
    _count(_who(address), now)
    e, vid = clean(email), visitor_id(email)
    row = _row(vid)
    if row.get("state") == "on":
        return {"sent": True}                      # already confirmed: nothing more is sent
    if row.get("confirm_at") and (now.timestamp() - float(row["confirm_at"])) < CONFIRM_EVERY:
        return {"sent": True}                      # one confirmation a day per address, whoever asks
    if not row and size() >= MAX_LIST:
        raise Refused(503, "remind_full", "Reminders can't take new addresses right now. Sign in free to turn them on in the app.")
    subject, text, html = confirm_email(e, vid)
    send(e, subject, text, html, None)
    _put(vid, {**row, "email": e, "state": "pending", "at": row.get("at") or now.isoformat(),
               "confirm_at": now.timestamp()})
    return {"sent": True}


def confirm_email(email: str, vid: str) -> tuple[str, str, str]:
    """(subject, text, html) of the one email sent before the address is confirmed."""
    from . import alerts, email_kit as kit, mail_tokens
    link = f"{alerts.email_link_base()}/reminders/tax/confirm?t={mail_tokens.make(vid, CONFIRM, email)}"
    subject = "Confirm your advance tax reminders"
    html, text = kit.render(
        "Confirm your advance tax reminders", [
            kit.para("Someone, we hope you, asked on stratlab.studio for an email before each advance tax due date (15 Dec, 15 Mar, "
                     "15 Jun and 15 Sep), a week before and the day before."),
            kit.para("Press the button to start them. If you didn't ask, ignore this email: nothing more will be sent."),
        ], kit.Footer(why="You get this one email because this address was typed on the advance tax page.",
                      legal="Dates as the Income-tax Act sets them. Facts, not tax advice."),
        label="Advance tax", summary="One click starts the reminders.", cta=("Start my reminders", link), subject=subject)
    return subject, text, html


def confirm(token: str, now: datetime | None = None) -> str | None:
    """The address a confirmation link starts reminders for (None for a bad or expired link)."""
    from . import mail_tokens
    got = mail_tokens.read(token, CONFIRM)
    if not got:
        return None
    vid, email = got
    row = _row(vid)
    if not row or clean(row.get("email")) != clean(email):
        return None
    _put(vid, {**row, "state": "on", "on_at": (now or datetime.now(timezone.utc)).isoformat()})
    return clean(email)


def address_of(token: str) -> str | None:
    """The address a confirmation link is for, read only (the page that asks before confirming)."""
    from . import mail_tokens
    got = mail_tokens.read(token, CONFIRM)
    if not got or clean(_row(got[0]).get("email")) != clean(got[1]):
        return None
    return clean(got[1])


def off(vid: str) -> bool:
    """Unsubscribed: the address itself is erased (only the state is kept, so the link still answers)."""
    row = _row(vid)
    if not row:
        return False
    _put(vid, {"state": "off", "at": row.get("at")})
    return True


PENDING_FOR = 8 * 86400            # an address never confirmed is erased after this (its link lives 7 days)
_pruned = {"day": ""}


def prune(now: datetime | None = None) -> int:
    """Once a day: erase each address that asked and never confirmed within PENDING_FOR. How many were erased."""
    now = now or datetime.now(timezone.utc)
    day = now.date().isoformat()
    if _pruned["day"] == day:
        return 0
    _pruned["day"] = day
    gone = 0
    for k, raw in db.all_settings_with_prefix(KEY):
        row = db.json_value(raw, {})
        if isinstance(row, dict) and row.get("state") == "pending" and now.timestamp() - float(row.get("confirm_at") or 0) > PENDING_FOR:
            db.delete_setting(k)
            gone += 1
    return gone


def size() -> int:
    return sum(1 for _ in db.all_settings_with_prefix(KEY))


def confirmed() -> list[tuple[str, str]]:
    """(id, address) of every confirmed visitor."""
    out = []
    for k, raw in db.all_settings_with_prefix(KEY):
        row = db.json_value(raw, {})
        if isinstance(row, dict) and row.get("state") == "on" and valid(row.get("email")):
            out.append(("v:" + k[len(KEY):], clean(row["email"])))
    return out


def counts() -> dict:
    """For Admin: how many asked, confirmed and stopped."""
    out = {"pending": 0, "on": 0, "off": 0}
    for _, raw in db.all_settings_with_prefix(KEY):
        row = db.json_value(raw, {})
        if isinstance(row, dict) and row.get("state") in out:
            out[row["state"]] += 1
    return out
