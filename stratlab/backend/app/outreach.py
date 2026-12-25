"""outreach138 (owner, 5 Dec: "automate it all"; CA email approved: "ca ok"): StratLab's own outreach email, sent from
outreach@stratlab.studio through the Zoho Mail API, so nobody sends it by hand.

Only messages in outreach_list.json go out; each one is a message the owner approved, word for word. The people they go to
are the server's private setting OUTREACH_PEOPLE, never in the repository (the owner, 25 Dec: "hide them all"). Each address gets
at most one email, ever (the ledger is kept in the settings before the send, so a restart or a timeout never sends
twice). At most OUTREACH_DAILY (10) a day and SEND_PER_PASS per hourly pass, Monday to Friday, 10 am to 6 pm India
time, and never after a campaign's "until" date. Nothing is sent unless OUTREACH_ON is on and Zoho is set up. Replies go
to the outreach@ alias, which lands in the admin@ mailbox.

Zoho setup, once (values go in Railway, never in chat): a Self Client at api-console.zoho.in with the scopes
ZohoMail.messages.CREATE,ZohoMail.accounts.READ; ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET and ZOHO_GRANT_CODE in Railway.
The grant code lives for minutes, so on start the service trades it for a refresh token at once and keeps that."""
import hashlib
import json
import threading
import time
from datetime import date, datetime
from pathlib import Path

import httpx

from . import db
from .config import settings
from .plans import IST

ACCOUNTS = "https://accounts.zoho.in/oauth/v2/token"
MAIL = "https://mail.zoho.in/api/accounts"
FROM = "outreach@stratlab.studio"
LIST = Path(__file__).with_name("outreach_list.json")

AUTH_KEY = "outreach:zoho"          # {"refresh", "code", "account"}: the refresh token, which grant code gave it, the mail account
SENT_KEY = "outreach:sent"          # {address: {"at", "campaign", "state", "tries"}}
DAY_KEY = "outreach:day"            # {"day": "YYYY-MM-DD", "n": sent that day}

HOURS = (10, 18)                    # India time, weekdays
SEND_PER_PASS = 2
MAX_TRIES = 3                       # a send Zoho refused (with an answer) is tried again on a later pass, up to this many times
SETUP_FOR = 15 * 60                 # the start-up trade of a grant code is retried for this long, then left
OPT_OUT = "If you'd rather not hear from us, reply \"no\" and we won't write again."

state = {"last_run": None, "sent": 0, "last_error": None, "setup": None}
_token: dict = {"value": None, "until": 0.0}


def on() -> bool:
    return (settings.OUTREACH_ON or "").strip().lower() in ("1", "on", "yes", "true")


def daily_cap() -> int:
    try:
        return max(0, int(settings.OUTREACH_DAILY or 10))
    except ValueError:
        return 10


def _code_id(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()[:16]


def _auth() -> dict:
    try:
        return json.loads(db.get_setting(AUTH_KEY) or "{}") or {}
    except ValueError:
        return {}


def ready() -> bool:
    return bool(settings.ZOHO_CLIENT_ID and settings.ZOHO_CLIENT_SECRET and _auth().get("refresh"))


# ---------- Zoho ----------
class ZohoError(RuntimeError):
    """Zoho answered and said no: nothing was sent."""


def trade_grant_code(client=httpx) -> bool:
    """The grant code in ZOHO_GRANT_CODE for a refresh token, once per code. True when one is kept for this code."""
    code = (settings.ZOHO_GRANT_CODE or "").strip()
    if not (code and settings.ZOHO_CLIENT_ID and settings.ZOHO_CLIENT_SECRET):
        return False
    if _auth().get("code") == _code_id(code) and _auth().get("refresh"):
        return True
    r = client.post(ACCOUNTS, timeout=15, data={"grant_type": "authorization_code", "code": code,
                                                 "client_id": settings.ZOHO_CLIENT_ID,
                                                 "client_secret": settings.ZOHO_CLIENT_SECRET})
    body = _json(r)
    if not body.get("refresh_token"):
        raise ZohoError(f"grant code not accepted ({body.get('error') or r.status_code}): generate a new one and update ZOHO_GRANT_CODE")
    db.set_setting(AUTH_KEY, json.dumps({"refresh": body["refresh_token"], "code": _code_id(code)}))
    _token.update(value=body.get("access_token"), until=time.time() + int(body.get("expires_in") or 3600) - 120)
    return True


def _json(r) -> dict:
    try:
        out = r.json()
        return out if isinstance(out, dict) else {}
    except ValueError:
        return {}


def access_token(client=httpx) -> str:
    if _token["value"] and time.time() < _token["until"]:
        return _token["value"]
    r = client.post(ACCOUNTS, timeout=15, data={"grant_type": "refresh_token", "refresh_token": _auth().get("refresh", ""),
                                                 "client_id": settings.ZOHO_CLIENT_ID,
                                                 "client_secret": settings.ZOHO_CLIENT_SECRET})
    body = _json(r)
    if not body.get("access_token"):
        raise ZohoError(f"token refresh refused ({body.get('error') or r.status_code})")
    _token.update(value=body["access_token"], until=time.time() + int(body.get("expires_in") or 3600) - 120)
    return _token["value"]


def _head(client) -> dict:
    return {"Authorization": f"Zoho-oauthtoken {access_token(client)}"}


def account_id(client=httpx) -> str:
    auth = _auth()
    if auth.get("account"):
        return str(auth["account"])
    r = client.get(MAIL, headers=_head(client), timeout=15)
    rows = _json(r).get("data") or []
    if r.status_code != 200 or not rows:
        raise ZohoError(f"mail account not readable ({r.status_code})")
    def has_from(row: dict) -> bool:       # the mailbox that holds the outreach@ alias, when Zoho lists it
        addrs = [a.get("mailId") for a in row.get("emailAddress") or []] + \
                [a.get("fromAddress") for a in row.get("sendMailDetails") or []]
        return FROM in [str(a or "").lower() for a in addrs]
    acct = str(next((x for x in rows if has_from(x)), rows[0]).get("accountId") or "")
    if not acct:
        raise ZohoError("mail account has no id")
    db.set_setting(AUTH_KEY, json.dumps({**auth, "account": acct}))
    return acct


def send_one(to: str, subject: str, text: str, client=httpx) -> None:
    """One plain-text email from outreach@. Raises ZohoError when Zoho answers no; other errors (a timeout) may have sent."""
    acct = account_id(client)
    r = client.post(f"{MAIL}/{acct}/messages", headers=_head(client), timeout=20,
                    json={"fromAddress": FROM, "toAddress": to, "subject": subject, "content": text,
                          "mailFormat": "plaintext", "askReceipt": "no"})
    code = (_json(r).get("status") or {}).get("code")
    if r.status_code != 200 or code not in (200, None):
        raise ZohoError(f"send refused ({r.status_code}/{code})")


# ---------- what goes out ----------
def people() -> dict[str, list[dict]]:
    """{campaign id: its people}, from OUTREACH_PEOPLE: each a real-looking address, once a campaign. Unset or unreadable: nobody."""
    try:
        given = json.loads(settings.OUTREACH_PEOPLE or "{}")
    except ValueError:
        state["last_error"] = "OUTREACH_PEOPLE isn't valid JSON, so nothing is sent"
        return {}
    out: dict = {}
    for cid, rows in (given.items() if isinstance(given, dict) else ()):
        seen: set = set()
        for p in rows if isinstance(rows, list) else ():
            addr = str(p.get("email") or "").strip().lower() if isinstance(p, dict) else ""
            if "@" in addr and addr not in seen:
                seen.add(addr)
                out.setdefault(cid, []).append(p)
    return out


def campaigns() -> list[dict]:
    try:
        listed = json.loads(LIST.read_text()).get("campaigns") or []
    except (OSError, ValueError):
        return []
    who = people()
    return [{**c, "to": who.get(c.get("id")) or []} for c in listed]


FIELDS = ("topic",)      # cr157: per-person words a campaign's approved text leaves open, besides the greeting


def fillable(c: dict, person: dict) -> bool:
    """Every per-person field the campaign's text uses has a value for this person (no letter goes out with "{topic}" in it)."""
    text = "\n".join(c.get("body") or [])
    return all(f"{{{f}}}" not in text or str(person.get(f) or "").strip() for f in FIELDS)


def letter(c: dict, person: dict) -> str:
    body = "\n\n".join(c["body"]).replace("{greeting}", person.get("greeting") or "there")
    for f in FIELDS:
        body = body.replace(f"{{{f}}}", str(person.get(f) or "").strip())
    return f"{body}\n\n{OPT_OUT}\n"


def queue(today: date, sent: dict) -> list[tuple[dict, dict]]:
    """(campaign, person) still to send, in list order: approved, in date, and not sent or given up on."""
    out = []
    for c in campaigns():
        if not c.get("approved") or (c.get("until") and today.isoformat() > c["until"]):
            continue
        for p in c.get("to") or []:
            addr = (p.get("email") or "").strip().lower()
            row = sent.get(addr)
            if addr and fillable(c, p) and (row is None or (row.get("state") == "refused" and row.get("tries", 0) < MAX_TRIES)):
                out.append((c, {**p, "email": addr}))
    return out


def open_now(now: datetime) -> bool:
    local = now.astimezone(IST)
    return local.weekday() < 5 and HOURS[0] <= local.hour < HOURS[1]


def run(now: datetime, client=httpx) -> int:
    """One pass, from the hourly lifecycle job. Returns how many were sent."""
    if not (on() and open_now(now) and ready()):
        return 0
    today = now.astimezone(IST).date()
    day = json.loads(db.get_setting(DAY_KEY) or "{}")
    n = day.get("n", 0) if day.get("day") == today.isoformat() else 0
    sent = json.loads(db.get_setting(SENT_KEY) or "{}")
    room = min(SEND_PER_PASS, daily_cap() - n)
    done = 0
    for c, p in queue(today, sent)[:max(0, room)]:
        addr = p["email"]
        tries = (sent.get(addr) or {}).get("tries", 0) + 1
        sent[addr] = {"at": now.isoformat(), "campaign": c["id"], "state": "sending", "tries": tries}
        db.set_setting(SENT_KEY, json.dumps(sent))         # kept before the send: a crash mid-send never sends twice
        try:
            send_one(addr, c["subject"], letter(c, p), client)
            sent[addr]["state"] = "sent"
            done += 1
            n += 1
        except ZohoError as e:
            sent[addr]["state"] = "refused"
            state["last_error"] = str(e)[:200]
        except Exception as e:                              # a timeout may have sent it: never tried again
            sent[addr]["state"] = "unknown"
            state["last_error"] = str(e)[:200]
        db.set_setting(SENT_KEY, json.dumps(sent))
        db.set_setting(DAY_KEY, json.dumps({"day": today.isoformat(), "n": n}))
    state.update(last_run=now.isoformat(), sent=done)
    if done:
        print(f"outreach: sent {done} ({n} today)")
    return done


def status() -> dict:
    sent = json.loads(db.get_setting(SENT_KEY) or "{}")
    left = len(queue(datetime.now(IST).date(), sent))
    counts: dict = {}
    for row in sent.values():
        counts[row.get("state")] = counts.get(row.get("state"), 0) + 1
    return {**state, "on": on(), "ready": ready(), "daily_cap": daily_cap(), "states": counts, "queued": left,
            "people": {c["id"]: len(c["to"]) for c in campaigns()}}


# ---------- the one-time setup at start ----------
def _setup_loop(clock=time.time, wait=time.sleep):
    end = clock() + SETUP_FOR
    while True:
        try:
            if trade_grant_code():
                state["setup"] = "ready"
                return
            state["setup"] = None
            return
        except ZohoError as e:                              # Zoho said no: a new code is needed
            state["setup"] = str(e)[:200]
            print("outreach:", state["setup"])
            return
        except Exception as e:                              # the network: try again for a while
            state["setup"] = f"waiting: {str(e)[:120]}"
            if clock() >= end:
                return
            wait(30)


def start():
    """On start: trade a new grant code for a refresh token while it's still valid. Ends within SETUP_FOR."""
    if settings.ZOHO_GRANT_CODE:
        threading.Thread(target=_setup_loop, daemon=True, name="outreach-setup").start()
