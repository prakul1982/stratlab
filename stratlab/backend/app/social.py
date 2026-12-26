"""Admin → Emails and posts → LinkedIn: the theme post on LinkedIn (and X, off), posted by the server (social103, owner 28 Nov: "daily posting on X and LinkedIn
fully automated; I have no time to post"). social104 (owner 2 Dec: "its posting on my personal ac from which i made the page not on the
stratlab page … dont post from my ac"): LinkedIn posts go out ONLY as the StratLab Company Page, never as a person.

Connecting: the owner presses Connect in Admin → Emails and posts → LinkedIn. The server makes a one-time state (and, for X, a PKCE verifier), keeps them sealed
for STATE_TTL seconds, and sends the browser to the network's own sign-in page; the network sends it back to
{PUBLIC_API_URL}/admin/social/<x|linkedin-page>/callback (the Kite login's pattern: the backend's own address, as the site's host serves
/admin as the app), where the state is checked and used up, the code is exchanged for tokens server-side, and the tokens are stored
sealed with the app's own vault (connect/vault.py, CONNECT_SECRET_KEY). No token is ever logged, put in an error, sent to the browser or
kept unsealed; Admin sees only the account's name and when the sign-in ends.

  - X: OAuth 2.0 Authorization Code with PKCE (S256), scopes tweet.read tweet.write users.read offline.access, a confidential client
    (X_CLIENT_ID / X_CLIENT_SECRET). The access token lasts two hours; before a post the server renews it with the refresh token, and X
    hands back a new refresh token each time, stored at once (the old one stops working).
  - LinkedIn: the Community Management API on a LinkedIn app of its own (LinkedIn allows no other product beside it), with its own keys
    LINKEDIN_PAGE_CLIENT_ID / LINKEDIN_PAGE_CLIENT_SECRET and scopes w_organization_social rw_organization_admin. After the sign-in the
    server lists the Company Pages the member is an ADMINISTRATOR of (organizationAcls); with one it is chosen, with several the owner picks
    the StratLab page in Admin. Posts go through the Posts API with author urn:li:organization:<id>, each with its image (Images API:
    initializeUpload, then the PNG, then the post's content.media). The sign-in lasts about 60 days; a refresh token, where LinkedIn gives
    one, renews it, else Admin says "reconnect" from LINKEDIN_WARN_DAYS days before. Stored under social:auth:linkedin-page.
  - The old personal sign-in (social103, stored under social:auth:linkedin) is never read for posting: Admin shows it as "Old personal
    sign-in, not used for posting" with Disconnect. Every call that would post or upload to LinkedIn passes _guard(), which refuses any
    author or owner that isn't an organization before anything leaves the machine.

Posting: at RUN_AT India time on each network's days (LinkedIn Monday, Wednesday and Friday unless the owner changes them; X Monday to
Saturday), when the network is connected and switched on (each is off until the owner turns it on; the LinkedIn switch can't be turned
on until a page is connected). The job (Job) sleeps until the next run time and does one bounded run: it picks the next theme
(social_post.pick), claims the day's slot in the post log with a compare-and-set (two runs, two containers or a restart never post twice),
sends, and writes what happened. A failure the network answered is tried once more RETRY_AFTER later; a second failure stays failed and
shows in Admin → Emails and posts → LinkedIn, in Needs your attention and as the network's row under Data sources (source_health). A send cut off without an
answer (a timeout, a restart mid-send) is "unknown" and never tried again by itself: it may have gone out.

X is behind SOCIAL_X (owner, 28 Nov: LinkedIn only for now, as X charges per post): off, Admin shows LinkedIn only and X never connects
or posts. Turned on, X posts once a day, one post with its link (about $0.20 each, X_COST_* below), no thread unless switched on, and
pauses for the month at its cap (X_MONTH_CAP, editable in Admin).

Nothing here runs in tests or the browser tests' fake world: the HTTP call refuses to leave the machine when SOCIAL_OFFLINE=1 or under
pytest, and tests replace HTTP with a fake."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from . import admin, db, job_status, leader, social_card, social_post
from .config import settings
from .connect import vault
from .responses import err

IST = timezone(timedelta(hours=5, minutes=30))

NAMES = {"x": "X", "linkedin": "LinkedIn"}
# social104: LinkedIn posts as the Company Page, through the Community Management API on an app of its own (its own keys)
VARS = {"x": ("X_CLIENT_ID", "X_CLIENT_SECRET"), "linkedin": ("LINKEDIN_PAGE_CLIENT_ID", "LINKEDIN_PAGE_CLIENT_SECRET")}
SCOPES = {"x": "tweet.read tweet.write users.read offline.access", "linkedin": "w_organization_social rw_organization_admin"}
DOOR = {"x": "x", "linkedin": "linkedin-page"}   # the callback's path part and the state's network: an old personal sign-in's state never fits
X_AUTHORIZE = "https://x.com/i/oauth2/authorize"
X_TOKEN = "https://api.x.com/2/oauth2/token"
X_ME = "https://api.x.com/2/users/me"
X_TWEETS = "https://api.x.com/2/tweets"
LI_AUTHORIZE = "https://www.linkedin.com/oauth/v2/authorization"
LI_TOKEN = "https://www.linkedin.com/oauth/v2/accessToken"
LI_POSTS = "https://api.linkedin.com/rest/posts"
LI_ACLS = "https://api.linkedin.com/rest/organizationAcls"
LI_ORGS = "https://api.linkedin.com/rest/organizations/"
LI_IMAGES = "https://api.linkedin.com/rest/images?action=initializeUpload"
ORG_URN = re.compile(r"urn:li:organization:\d{1,20}")
ORGS_MAX = 20                        # pages listed after a sign-in (the member administers these)

STATE_KEY = "social:oauth"           # {sha256(state): {"net", "verifier" (sealed), "at"}}: sign-ins under way
AUTH_KEY = "social:auth:"            # + x / linkedin-page: the stored sign-in (tokens sealed)
LEGACY_KEY = "social:auth:linkedin"  # social103's personal LinkedIn sign-in: shown, disconnectable, NEVER used to post
CONF_KEY = "social:conf"             # {"x": {"enabled": bool}, "linkedin": {...}}
LOG_KEY = "social:log"               # the post log, newest last
STATE_TTL = 600                      # seconds a sign-in may take
STATES_MAX = 6
RUN_AT, RUN_UNTIL = "09:40", "13:40"  # India time: the day's post goes at RUN_AT; a retry or a late start no later than RUN_UNTIL
RUN_DAYS = (0, 1, 2, 3, 4, 5)        # Monday to Saturday (X's days)
DAYS = {"x": RUN_DAYS, "linkedin": (0, 2, 4)}   # social104: LinkedIn three times a week, Monday, Wednesday and Friday (the owner can change them)
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
RETRY_AFTER = 15 * 60                # a failed post is tried once more this long after
SENDING_STALE = 10 * 60              # a "sending" row this old was cut off (a restart mid-send): unknown, never sent again by itself
MANUAL_GAP = 10 * 60                 # "Post now" at most once in this long per network (a double click is not two posts)
REFRESH_BEFORE = 5 * 60              # an X token this close to its end is renewed before use
LINKEDIN_WARN_DAYS = 7
LOG_KEEP = 100                       # rows kept (more than REPEAT_DAYS of both networks); the newest TEXT_KEEP keep their whole text
TEXT_KEEP = 30
SHOW = 20                            # rows Admin lists
PREVIEW_FOR = 600                    # seconds the next post's preview is kept
TIMEOUT = 20.0


class SocialError(Exception):
    """A step that didn't work, in words fit for Admin (never a token). `ambiguous`: the network may have acted (a timeout on a post)."""

    def __init__(self, message: str, status: int | None = None, ambiguous: bool = False, reconnect: bool = False):
        super().__init__(message)
        self.status, self.ambiguous, self.reconnect = status, ambiguous, reconnect


def x_on() -> bool:
    """X is behind SOCIAL_X (owner, 28 Nov: LinkedIn only for now, as X charges for every post): off, X is hidden in Admin, can't be
    connected and never posts; its code stays ready for the day it is turned on."""
    return bool(getattr(settings, "SOCIAL_X", False))


def nets() -> tuple[str, ...]:
    """The networks in use: LinkedIn always, X only with SOCIAL_X."""
    return tuple(n for n in NAMES if n != "x" or x_on())


def offline() -> bool:
    return os.environ.get("SOCIAL_OFFLINE", "").strip() == "1" or "PYTEST_CURRENT_TEST" in os.environ


def _real_http(method: str, url: str, **kw) -> httpx.Response:
    if offline():
        raise SocialError("Posting is off on this machine (tests or the local fake world): no call to X or LinkedIn is made.")
    with httpx.Client(timeout=TIMEOUT) as c:
        return c.request(method, url, **kw)


HTTP = _real_http                    # tests put a fake here


_TOKENISH = re.compile(r"[A-Za-z0-9_\-.~+/=]{32,}")


def clean(text) -> str:
    """An error for Admin: one line, no long token-like strings, no query strings, at most 200 characters."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = re.sub(r"https?://\S+", lambda m: re.sub(r"[?#].*$", "", m.group(0)), t)
    t = _TOKENISH.sub("…", t)
    return t[:200]


def _why(r: httpx.Response, who: str) -> str:
    """What the network said about a refused call, from its JSON (title, detail, error_description, message), never a header."""
    try:
        j = r.json()
    except Exception:
        j = {}
    bits = []
    if isinstance(j, dict):
        for k in ("title", "detail", "error_description", "error", "message"):
            v = j.get(k)
            if isinstance(v, str) and v and v not in bits:
                bits.append(v)
        errs = j.get("errors")
        if isinstance(errs, list) and errs and isinstance(errs[0], dict):
            m = errs[0].get("message") or errs[0].get("detail")
            if isinstance(m, str) and m not in bits:
                bits.append(m)
    said = clean("; ".join(bits)) or "no reason given"
    return f"{who} answered {r.status_code}: {said}"


def _guard(method: str, url: str, kw: dict) -> None:
    """social104 (owner, 2 Dec: "dont post from my ac"): every call that would post or upload to LinkedIn carries an organization as its
    author or owner, or it is refused here, before anything leaves the machine. A person's URN anywhere in what would be sent to LinkedIn
    is refused too, whatever the address."""
    if "linkedin.com" not in url or method.upper() not in ("POST", "PUT"):
        return
    body = kw.get("json")
    said = json.dumps(body) if body is not None else ""
    if "urn:li:person" in said or "urn:li:member" in said:
        raise SocialError("Refused: StratLab never posts on LinkedIn as a person, only as its Company Page.")
    if url.startswith(LI_POSTS) and method.upper() == "POST":
        who = (body or {}).get("author") if isinstance(body, dict) else None
    elif url.startswith(LI_IMAGES):
        who = ((body or {}).get("initializeUploadRequest") or {}).get("owner") if isinstance(body, dict) else None
    else:
        return
    if not ORG_URN.fullmatch(str(who or "")):
        raise SocialError("Refused: a LinkedIn post goes out only as the StratLab Company Page (an organization), never as a person.")


def _call(method: str, url: str, who: str, **kw) -> httpx.Response:
    _guard(method, url, kw)
    try:
        return HTTP(method, url, **kw)
    except SocialError:
        raise
    except (httpx.TimeoutException, httpx.RemoteProtocolError, httpx.ReadError) as e:
        raise SocialError(f"{who} didn't answer in time ({e.__class__.__name__}).", ambiguous=True)
    except httpx.HTTPError as e:
        raise SocialError(f"Couldn't reach {who} ({e.__class__.__name__}).")


# ---------- settings ----------
def _now() -> float:
    return time.time()


def _iso(t: float | None = None) -> str:
    return datetime.fromtimestamp(_now() if t is None else t, timezone.utc).isoformat(timespec="seconds")


def client(net: str) -> tuple[str, str]:
    a, b = VARS[net]
    return (getattr(settings, a, "") or "").strip(), (getattr(settings, b, "") or "").strip()


def configured(net: str) -> bool:
    return all(client(net))


def redirect_uri(net: str) -> str:
    return f"{settings.PUBLIC_API_URL}/admin/social/{DOOR[net]}/callback"


def auth_key(net: str) -> str:
    """Where a network's sign-in is kept: LinkedIn's is the Company Page's (social104), never the old personal one (LEGACY_KEY)."""
    return AUTH_KEY + DOOR[net]


def auth(net: str) -> dict:
    return db.json_value(db.get_setting(auth_key(net)), {})


def page_of(a: dict) -> dict | None:
    """The Company Page a LinkedIn sign-in posts as: {"id", "name"}, or None until one is chosen (or when what is stored isn't a page)."""
    acc = a.get("account") or {}
    org = str(acc.get("org") or "")
    if not re.fullmatch(r"\d{1,20}", org):
        return None
    hit = next((o for o in acc.get("orgs") or [] if str(o.get("id")) == org), None)
    return {"id": org, "name": str((hit or {}).get("name") or f"Company Page {org}")}


def signed_in(net: str) -> bool:
    a = auth(net)
    return bool(a.get("access")) and not a.get("broken")


def connected(net: str) -> bool:
    """Ready to post: signed in, and for LinkedIn a Company Page chosen."""
    a = auth(net)
    return bool(a.get("access")) and not a.get("broken") and (net != "linkedin" or page_of(a) is not None)


def legacy() -> dict | None:
    """social103's personal LinkedIn sign-in, if one is still stored: its name and since when. Shown so the owner can disconnect it; never
    used to post."""
    a = db.json_value(db.get_setting(LEGACY_KEY), {})
    if not a.get("access"):
        return None
    return {"name": str((a.get("account") or {}).get("name") or "your LinkedIn profile")[:80], "connected_at": a.get("connected_at")}


def forget_legacy() -> None:
    db.delete_setting(LEGACY_KEY)


# X's API is pay-per-use (lead, 28 Nov 2026, from third-party guides): what one call costs, in US dollars. One place to change them.
X_COST_LINK_POST = 0.20              # a post with a link in it (the daily post: its link to the theme page)
X_COST_PLAIN_POST = 0.015            # a post with no link
X_COST_REPLY = 0.01                  # a reply (a thread's further posts, none with a link)
X_MONTH_CAP = 31                     # X posts a month (a thread counts once) before X posting pauses until the 1st; the owner can change it
CAP_MAX = 200


def _days(v, net: str) -> tuple[int, ...]:
    if isinstance(v, list) and v and all(isinstance(d, int) and 0 <= d <= 6 for d in v):
        return tuple(sorted(set(v)))
    return DAYS[net]


def conf() -> dict:
    """Each network's switch (off until the owner turns it on) and posting days; for X also the monthly cap and whether facts go on as
    replies (off). social104: LinkedIn's switch of social103 (posting as the person) counts for nothing: off until turned on for the page."""
    c = db.json_value(db.get_setting(CONF_KEY), {})
    out = {n: {"enabled": bool((c.get(n) or {}).get("enabled")) and (n != "linkedin" or (c.get(n) or {}).get("page") is True),
               "days": _days((c.get(n) or {}).get("days"), n)} for n in NAMES}
    x = c.get("x") or {}
    cap = x.get("cap")
    out["x"].update(cap=int(cap) if isinstance(cap, int) and 0 <= cap <= CAP_MAX else X_MONTH_CAP, thread=bool(x.get("thread")))
    return out


def set_conf(net: str, **fields) -> dict:
    def fn(raw):
        c = db.json_value(raw, {})
        cur = dict(c.get(net) or {})
        if net == "linkedin" and cur.get("page") is not True:      # social103's switch (as the person) never carries over
            cur.pop("enabled", None)
        c[net] = {**cur, **fields, **({"page": True} if net == "linkedin" else {})}
        return json.dumps(c)
    db.update_setting(CONF_KEY, fn)
    return conf()


def month_of(today: date | None = None) -> str:
    return (today or datetime.now(IST).date()).strftime("%Y-%m")


def x_month(today: date | None = None, rs: list[dict] | None = None) -> dict:
    """This month's X posts (India time; a thread counts once, a post that may have gone out counts) and their estimated cost in dollars:
    the first post of each with its link at X_COST_LINK_POST, each reply at X_COST_REPLY."""
    m = month_of(today)
    posts = replies = 0
    for r in rs if rs is not None else rows():
        if r.get("net") != "x" or not str(r.get("day") or "").startswith(m):
            continue
        n = len(r.get("ids") or [])
        if n or r.get("status") in ("posted", "unknown", "sending"):
            posts += 1
            replies += max(0, n - 1)
    return {"month": m, "posts": posts, "replies": replies, "cost_usd": round(posts * X_COST_LINK_POST + replies * X_COST_REPLY, 2)}


def x_capped(today: date | None = None) -> str | None:
    """Why X posting is paused for the month (its cap reached), or None."""
    cap = conf()["x"]["cap"]
    got = x_month(today)
    if got["posts"] < cap:
        return None
    d = (today or datetime.now(IST).date())
    nxt = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
    return (f"X posting is paused: this month's {got['posts']} post{'s' if got['posts'] != 1 else ''} reached the cap of {cap}. It starts again on "
            f"{nxt.day} {nxt.strftime('%b')}, or raise the cap here.")


def enabled(net: str) -> bool:
    return conf()[net]["enabled"]


def set_enabled(net: str, on: bool) -> dict:
    return set_conf(net, enabled=bool(on))


def rows() -> list[dict]:
    return [r for r in db.json_value(db.get_setting(LOG_KEY), []) if isinstance(r, dict)]


def _trim(rs: list[dict]) -> list[dict]:
    rs = rs[-LOG_KEEP:]
    for r in rs[:-TEXT_KEEP]:
        if r.get("status") in ("posted", "unknown", "failed") and r.get("parts"):
            r["first"] = (r["parts"][0] or "")[:140]
            r.pop("parts", None)
        if r.get("status") in ("posted", "unknown", "failed"):
            r.pop("card", None)
    return rs


def _update_rows(fn) -> list[dict]:
    """Change the log atomically: fn(rows) returns the new rows, or None to leave them. Returns the rows afterwards."""
    def wrap(raw):
        got = fn([r for r in db.json_value(raw, []) if isinstance(r, dict)])
        return None if got is None else json.dumps(_trim(got), separators=(",", ":"), ensure_ascii=False)
    return [r for r in db.json_value(db.update_setting(LOG_KEY, wrap), []) if isinstance(r, dict)]


def _patch(rid: str, **fields) -> dict | None:
    fields["updated"] = _iso()

    def fn(rs):
        for r in rs:
            if r.get("id") == rid:
                r.update(fields)
                return rs
        return None
    return next((r for r in _update_rows(fn) if r.get("id") == rid), None)


# ---------- connecting ----------
def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def challenge(verifier: str) -> str:
    """PKCE S256: base64url(sha256(verifier)) without padding."""
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def start(net: str) -> str:
    """The network's sign-in address for a new connection (state and PKCE kept sealed for STATE_TTL seconds)."""
    if net not in NAMES:
        raise SocialError("Unknown network.")
    if not configured(net):
        a, b = VARS[net]
        raise SocialError(f"{a} and {b} aren't set on the server: add them in Railway → Variables, then redeploy.")
    if not vault.ready():
        raise SocialError("CONNECT_SECRET_KEY isn't set on the server, so a sign-in can't be stored safely: add it in Railway → Variables.")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    now = _now()

    def fn(raw):
        st = {k: v for k, v in db.json_value(raw, {}).items() if isinstance(v, dict) and now - float(v.get("at") or 0) < STATE_TTL}
        st[_hash(state)] = {"net": DOOR[net], "verifier": vault.seal(verifier), "at": now}
        return json.dumps(dict(sorted(st.items(), key=lambda kv: kv[1]["at"])[-STATES_MAX:]))
    db.update_setting(STATE_KEY, fn)
    cid = client(net)[0]
    if net == "x":
        q = {"response_type": "code", "client_id": cid, "redirect_uri": redirect_uri(net), "scope": SCOPES[net], "state": state,
             "code_challenge": challenge(verifier), "code_challenge_method": "S256"}
        return f"{X_AUTHORIZE}?{urlencode(q)}"
    q = {"response_type": "code", "client_id": cid, "redirect_uri": redirect_uri(net), "scope": SCOPES[net], "state": state}
    return f"{LI_AUTHORIZE}?{urlencode(q)}"


def take_state(net: str, state: str) -> str | None:
    """The PKCE verifier of a sign-in under way for `net` with this state, used up (a state answers once); None when there is none, it
    is older than STATE_TTL or it was made for the other network."""
    if not state or len(state) > 200:
        return None
    h, now, got = _hash(state), _now(), {}

    def fn(raw):
        st = db.json_value(raw, {})
        hit = st.pop(h, None)
        got["hit"] = hit
        return json.dumps(st) if hit is not None else None
    db.update_setting(STATE_KEY, fn)
    hit = got.get("hit")
    if not isinstance(hit, dict) or hit.get("net") != DOOR[net] or now - float(hit.get("at") or 0) >= STATE_TTL:
        return None
    return vault.unseal(hit.get("verifier")) or None


def _store(net: str, tok: dict, account: dict, old: dict | None = None) -> dict:
    now = _now()
    access = tok.get("access_token")
    if not isinstance(access, str) or not access:
        raise SocialError(f"{NAMES[net]} sent no access token.")
    refresh = tok.get("refresh_token")
    a = {"access": vault.seal(access),
         "refresh": vault.seal(refresh) if isinstance(refresh, str) and refresh else (old or {}).get("refresh"),
         "expires_at": now + float(tok.get("expires_in") or (7200 if net == "x" else 60 * 86400)),
         "refresh_expires_at": now + float(tok["refresh_token_expires_in"]) if tok.get("refresh_token_expires_in") else (old or {}).get("refresh_expires_at"),
         "scope": str(tok.get("scope") or SCOPES[net])[:200], "account": account,
         "connected_at": (old or {}).get("connected_at") or _iso(now), "refreshed_at": _iso(now)}
    db.set_setting(auth_key(net), json.dumps(a))
    return a


def finish(net: str, code: str, state: str, error: str = "") -> str:
    """The network sent the owner back: check and use up the state, exchange the code, store the sign-in. Returns a short result word for
    the Admin page: connected, pick_page (LinkedIn: several pages, the owner picks one), no_page, denied, expired, failed."""
    verifier = take_state(net, state)
    if verifier is None:
        return "expired"
    if error or not code:
        return "denied"
    cid, secret = client(net)
    try:
        if net == "x":
            r = _call("POST", X_TOKEN, "X", data={"code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri(net),
                                                  "code_verifier": verifier, "client_id": cid}, auth=(cid, secret))
            if r.status_code != 200:
                raise SocialError(_why(r, "X"))
            tok = r.json()
            me = _call("GET", X_ME, "X", headers={"Authorization": f"Bearer {tok.get('access_token')}"})
            d = (me.json() or {}).get("data") if me.status_code == 200 else None
            account = {"id": str((d or {}).get("id") or ""), "name": f"@{d['username']}" if d and d.get("username") else "your X account"}
        else:
            r = _call("POST", LI_TOKEN, "LinkedIn", data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri(net),
                                                         "client_id": cid, "client_secret": secret})
            if r.status_code != 200:
                raise SocialError(_why(r, "LinkedIn"))
            tok = r.json()
            orgs = admin_pages(str(tok.get("access_token") or ""))
            if not orgs:
                _note_problem(net, "LinkedIn says this member isn't an administrator of any Company Page. Sign in as an admin of the StratLab "
                                   "page (the page's Admin tools → Manage admins), then press Connect again.")
                return "no_page"
            old = auth(net)
            keep = str((old.get("account") or {}).get("org") or "")
            org = orgs[0]["id"] if len(orgs) == 1 else (keep if any(o["id"] == keep for o in orgs) else None)
            account = {"orgs": orgs, "org": org, "name": next((o["name"] for o in orgs if o["id"] == org), None)}
        _store(net, tok, account)
    except (SocialError, ValueError) as e:
        _note_problem(net, f"Connecting failed: {clean(e)}")
        return "failed"
    _note_problem(net, None)
    forget_preview()
    return "pick_page" if net == "linkedin" and not account.get("org") else "connected"


def _li_headers(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}", "LinkedIn-Version": li_version(), "X-Restli-Protocol-Version": "2.0.0"}


def admin_pages(tok: str) -> list[dict]:
    """The Company Pages the signed-in member is an approved ADMINISTRATOR of: [{"id", "name", "vanity"}], at most ORGS_MAX."""
    r = _call("GET", f"{LI_ACLS}?q=roleAssignee&role=ADMINISTRATOR&state=APPROVED", "LinkedIn", headers=_li_headers(tok))
    if r.status_code != 200:
        raise SocialError(_why(r, "LinkedIn") + " (listing the pages you administer)")
    ids: list[str] = []
    for e in (r.json() or {}).get("elements") or []:
        urn = str((e or {}).get("organization") or (e or {}).get("organizationTarget") or "")
        if ORG_URN.fullmatch(urn) and (e.get("role") in (None, "ADMINISTRATOR")) and urn.rsplit(":", 1)[1] not in ids:
            ids.append(urn.rsplit(":", 1)[1])
    out = []
    for oid in ids[:ORGS_MAX]:
        name, vanity = f"Company Page {oid}", None
        try:
            o = _call("GET", f"{LI_ORGS}{oid}", "LinkedIn", headers=_li_headers(tok))
            if o.status_code == 200:
                j = o.json() or {}
                name = str(j.get("localizedName") or name)[:80]
                vanity = str(j.get("vanityName") or "")[:80] or None
        except SocialError:
            pass
        out.append({"id": oid, "name": name, "vanity": vanity})
    return out


def choose_page(org: str) -> dict:
    """Admin picks which of the listed Company Pages LinkedIn posts as (one the member administers, as listed at the sign-in)."""
    a = auth("linkedin")
    if not a.get("access"):
        raise SocialError("Connect the StratLab Company Page first.")
    orgs = (a.get("account") or {}).get("orgs") or []
    hit = next((o for o in orgs if str(o.get("id")) == str(org)), None)
    if not hit:
        raise SocialError("That page isn't one this sign-in administers: press Connect again to list them afresh.")
    db.set_setting(auth_key("linkedin"), json.dumps({**a, "account": {**a["account"], "org": str(hit["id"]), "name": hit.get("name")}}))
    forget_preview()
    return hit


def disconnect(net: str) -> None:
    """Forget the stored sign-in here (and switch the network off). The app stays allowed in the network's own settings until removed there."""
    db.delete_setting(auth_key(net))
    set_enabled(net, False)
    _note_problem(net, None)


PROBLEM_KEY = "social:problem:"


def _note_problem(net: str, text: str | None) -> None:
    try:
        if text:
            db.set_setting(PROBLEM_KEY + net, json.dumps({"text": clean(text), "at": _iso()}))
        else:
            db.delete_setting(PROBLEM_KEY + net)
    except Exception:
        pass


def problem(net: str) -> dict | None:
    p = db.json_value(db.get_setting(PROBLEM_KEY + net), {})
    return p if p.get("text") else None


# ---------- tokens ----------
_refresh_lock = threading.Lock()


def refresh_x() -> dict:
    """Renew X's access token with the stored refresh token; X hands back a new refresh token, stored at once (the old one is spent)."""
    with _refresh_lock:
        a = auth("x")
        if a.get("access") and float(a.get("expires_at") or 0) - _now() > REFRESH_BEFORE:
            return a                                     # another caller renewed it meanwhile
        rt = vault.unseal(a.get("refresh"))
        if not rt:
            raise SocialError("X's stored sign-in can't be renewed (no refresh token, or CONNECT_SECRET_KEY changed): press Connect X again.",
                              reconnect=True)
        cid, secret = client("x")
        r = _call("POST", X_TOKEN, "X", data={"refresh_token": rt, "grant_type": "refresh_token", "client_id": cid}, auth=(cid, secret))
        if r.status_code != 200:
            why = _why(r, "X")
            if r.status_code in (400, 401):
                db.set_setting(AUTH_KEY + "x", json.dumps({**a, "broken": why}))
                raise SocialError(f"X turned the stored sign-in down ({why}): press Connect X again.", status=r.status_code, reconnect=True)
            raise SocialError(why, status=r.status_code)
        return _store("x", r.json(), a.get("account") or {}, old=a)


def refresh_linkedin(a: dict) -> dict:
    """Renew the Company Page sign-in with its refresh token, where LinkedIn gave one (apps it allows programmatic refresh); the account
    (the pages and the one chosen) is kept."""
    with _refresh_lock:
        rt = vault.unseal(a.get("refresh"))
        if not rt:
            return a
        cid, secret = client("linkedin")
        r = _call("POST", LI_TOKEN, "LinkedIn", data={"grant_type": "refresh_token", "refresh_token": rt, "client_id": cid, "client_secret": secret})
        if r.status_code != 200:
            raise SocialError(f"LinkedIn didn't renew the sign-in ({_why(r, 'LinkedIn')}): press Reconnect LinkedIn.", status=r.status_code,
                              reconnect=True)
        return _store("linkedin", r.json(), a.get("account") or {}, old=a)


def access_token(net: str) -> tuple[str, dict]:
    a = auth(net)
    if not a.get("access"):
        raise SocialError(f"{NAMES[net]} isn't connected: press Connect {NAMES[net]} in Admin → Emails and posts → LinkedIn.", reconnect=True)
    if a.get("broken"):
        raise SocialError(f"{NAMES[net]} turned the stored sign-in down: press Connect {NAMES[net]} again.", reconnect=True)
    if net == "x" and float(a.get("expires_at") or 0) - _now() <= REFRESH_BEFORE:
        a = refresh_x()
    if net == "linkedin" and float(a.get("expires_at") or 0) - _now() <= REFRESH_BEFORE and a.get("refresh") \
            and float(a.get("refresh_expires_at") or 0) > _now():
        a = refresh_linkedin(a)
    if net == "linkedin" and float(a.get("expires_at") or 0) <= _now():
        raise SocialError("LinkedIn's sign-in has run out (it lasts about 60 days): press Reconnect LinkedIn in Admin → Emails and posts → LinkedIn.", reconnect=True)
    tok = vault.unseal(a.get("access"))
    if not tok:
        raise SocialError(f"The stored {NAMES[net]} sign-in can't be opened (CONNECT_SECRET_KEY changed?): press Connect {NAMES[net]} again.",
                          reconnect=True)
    return tok, a


# ---------- posting ----------
def li_version(today: date | None = None) -> str:
    """The LinkedIn-Version header: LINKEDIN_API_VERSION when set, else the month two months back (a version LinkedIn has published and
    still serves: each is served for a year)."""
    v = (os.environ.get("LINKEDIN_API_VERSION") or "").strip()
    if re.fullmatch(r"\d{6}", v):
        return v
    d = (today or datetime.now(IST).date()).replace(day=1) - timedelta(days=40)
    return d.strftime("%Y%m")


_LI_RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")


def li_escape(text: str) -> str:
    """LinkedIn's commentary is "little text": its reserved characters are escaped, or the post is cut off at the first one."""
    return _LI_RESERVED.sub(r"\\\1", text)


def li_commentary(text: str) -> str:
    """The post's words as little text: everything escaped, and each hashtag ("#Aerospace" after a space or a line's start) written as
    LinkedIn's hashtag template so it is a hashtag, not a plain "#"."""
    out = li_escape(text)
    return re.sub(r"(^|(?<=\s))\\#([A-Za-z][A-Za-z0-9]{0,40})\b", r"{hashtag|\\#|\2}", out, flags=re.M)


def send_x(parts: list[str], ids: list[str], on_part) -> list[str]:
    """Post the parts as a thread, each a reply to the one before, from where `ids` (parts already up) stops. on_part(ids) after each."""
    ids = list(ids)
    tok, a = access_token("x")
    renewed = False
    i = len(ids)
    while i < len(parts):
        body: dict = {"text": parts[i]}
        if ids:
            body["reply"] = {"in_reply_to_tweet_id": ids[-1]}
        r = _call("POST", X_TWEETS, "X", json=body, headers={"Authorization": f"Bearer {tok}"})
        if r.status_code == 401 and not renewed:          # ended early: renewed once, the same part sent again
            renewed = True
            db.set_setting(AUTH_KEY + "x", json.dumps({**auth("x"), "expires_at": 0}))
            tok, a = access_token("x")
            continue
        if r.status_code not in (200, 201):
            raise SocialError(_why(r, "X"), status=r.status_code)
        pid = str(((r.json() or {}).get("data") or {}).get("id") or "")
        if not pid:
            raise SocialError("X took the post but sent back no id.", ambiguous=True)
        ids.append(pid)
        on_part(ids)
        i += 1
    return ids


def x_url(a: dict, pid: str) -> str:
    name = str((a.get("account") or {}).get("name") or "").lstrip("@")
    return f"https://x.com/{name or 'i/web'}/status/{pid}"


def upload_image(tok: str, owner: str, png: bytes) -> str:
    """The post's image on LinkedIn (Images API): initializeUpload as the page, then the PNG to the address LinkedIn gives (a LinkedIn
    address only: the token never goes anywhere else); its urn:li:image id."""
    r = _call("POST", LI_IMAGES, "LinkedIn", json={"initializeUploadRequest": {"owner": owner}}, headers=_li_headers(tok))
    if r.status_code not in (200, 201):
        raise SocialError(_why(r, "LinkedIn") + " (starting the image upload)", status=r.status_code, reconnect=r.status_code == 401)
    v = (r.json() or {}).get("value") or {}
    url, image = str(v.get("uploadUrl") or ""), str(v.get("image") or "")
    host = (urlparse(url).hostname or "").lower()
    if not url.startswith("https://") or not (host == "linkedin.com" or host.endswith(".linkedin.com")) or not image.startswith("urn:li:image:"):
        raise SocialError("LinkedIn's image upload answer wasn't one StratLab can use (no LinkedIn upload address or image id).")
    up = _call("PUT", url, "LinkedIn", content=png, headers={"Authorization": f"Bearer {tok}", "Content-Type": "image/png"})
    if up.status_code not in (200, 201):
        raise SocialError(_why(up, "LinkedIn") + " (uploading the image)", status=up.status_code)
    return image


def send_linkedin(text: str, png: bytes | None = None, alt: str = "") -> str:
    """One post as the Company Page (author urn:li:organization:<id>, never a person), with its image when there is one."""
    tok, a = access_token("linkedin")
    page = page_of(a)
    if not page:
        raise SocialError("No Company Page is chosen for LinkedIn: pick the StratLab page in Admin → Emails and posts → LinkedIn.", reconnect=True)
    author = f"urn:li:organization:{page['id']}"
    if not ORG_URN.fullmatch(author):
        raise SocialError("Refused: a LinkedIn post goes out only as the StratLab Company Page.")
    body = {"author": author, "commentary": li_commentary(text), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    if png:
        body["content"] = {"media": {"id": upload_image(tok, author, png), "altText": clean(alt)[:300] or "A chart of the post's figures"}}
    r = _call("POST", LI_POSTS, "LinkedIn", json=body, headers=_li_headers(tok))
    if r.status_code not in (200, 201):
        raise SocialError(_why(r, "LinkedIn"), status=r.status_code, reconnect=r.status_code == 401)
    urn = r.headers.get("x-restli-id") or r.headers.get("x-linkedin-id") or ""
    return urn


def _health(net: str, ok: bool, error: str | None = None) -> None:
    try:
        from . import source_health
        source_health.record(net, ok, error)
    except Exception:
        pass


def deliver(row: dict) -> dict:
    """Send one claimed row (status "sending") and write how it went. Never raises."""
    net, rid = row["net"], row["id"]
    try:
        if net == "x":
            ids = send_x(row.get("parts") or [], row.get("ids") or [], lambda got: _patch(rid, ids=list(got)))
            out = _patch(rid, status="posted", ids=ids, url=x_url(auth("x"), ids[0]) if ids else None, error=None)
        else:
            card = row.get("card")
            png = None
            if isinstance(card, dict):
                th = row.get("theme") or {}
                png = social_card.render(card, str(th.get("region") or "US"), str(th.get("label") or ""))
            urn = send_linkedin((row.get("parts") or [""])[0], png, f"{(card or {}).get('title') or ''}. {(card or {}).get('sub') or ''}")
            out = _patch(rid, status="posted", ids=[urn] if urn else [], url=f"https://www.linkedin.com/feed/update/{urn}/" if urn else None,
                         error=None)
        _health(net, True)
        _note_problem(net, None)
        return out or row
    except SocialError as e:
        status = "unknown" if e.ambiguous else "failed"
        text = clean(e) + (" It may have gone out: look at the profile before posting again." if e.ambiguous else "")
        out = _patch(rid, status=status, error=text) or {**row, "status": status, "error": text}
        _health(net, False, clean(e))
        if e.reconnect:
            _note_problem(net, clean(e))
        return out
    except Exception as e:                                # a fault of ours: said, never a crash of the job
        text = clean(f"The post couldn't be sent ({e.__class__.__name__}).")
        _health(net, False, text)
        return _patch(rid, status="failed", error=text) or {**row, "status": "failed", "error": text}


def _new_row(net: str, kind: str, day: str, post: dict) -> dict:
    t = _iso()
    return {"id": secrets.token_hex(6), "net": net, "kind": kind, "day": day, "theme": post["theme"], "parts": post["parts"],
            "link": post["link"], "insight": post.get("insight"), **({"card": post["card"]} if post.get("card") else {}),
            "status": "sending", "attempts": 1, "ids": [], "url": None, "error": None, "at": t, "updated": t}


def claim_daily(net: str, day: str, post: dict) -> dict | None:
    """The day's slot for `net`, claimed atomically: the new row, or None when the day already has one (posted, failed or under way)."""
    row = _new_row(net, "daily", day, post)

    def fn(rs):
        if any(r.get("net") == net and r.get("kind") == "daily" and r.get("day") == day for r in rs):
            return None
        return rs + [row]
    return row if any(r.get("id") == row["id"] for r in _update_rows(fn)) else None


def _age(r: dict) -> float:
    try:
        return _now() - datetime.fromisoformat(str(r.get("updated") or r.get("at"))).timestamp()
    except ValueError:
        return 0.0


def claim_retry(net: str, day: str) -> dict | None:
    """The day's failed row, claimed for its one more try (RETRY_AFTER after the failure); None when there is none to try."""
    got: dict = {}

    def fn(rs):
        for r in rs:
            if r.get("net") == net and r.get("kind") == "daily" and r.get("day") == day and r.get("status") == "failed" \
                    and int(r.get("attempts") or 1) < 2 and _age(r) >= RETRY_AFTER:
                r.update(status="sending", attempts=int(r.get("attempts") or 1) + 1, updated=_iso())
                got["row"] = dict(r)
                return rs
        return None
    _update_rows(fn)
    return got.get("row")


def settle_stale() -> None:
    """A row left "sending" by a stopped server: unknown (it may have gone out), never sent again by itself."""
    def fn(rs):
        hit = False
        for r in rs:
            if r.get("status") == "sending" and _age(r) >= SENDING_STALE:
                r.update(status="unknown", updated=_iso(),
                         error="The server stopped while posting. Look at the profile to see whether it went out; it isn't sent again by itself.")
                hit = True
        return rs if hit else None
    _update_rows(fn)


_preview: dict = {}
_preview_lock = threading.Lock()


def gather(v: dict) -> dict:
    """What a LinkedIn post may say beside the theme's page, each from stored data with its date (social104, social_insights.snapshot):
    the heatmap's stored month and year-so-far changes of the theme's companies, their latest-year profit and three-year revenue growth
    from the screens' index, the other market's page of the same theme, how many public themes list each company, and the stored dollar
    rate. A part that can't be read is left out (its insight type is skipped), never guessed."""
    from . import heatmap, public_themes, screens
    region = v["region"]
    syms = {c.get("symbol") for x in v.get("layers") or [] for c in x.get("companies") or [] if c.get("symbol")}
    out: dict = {}
    try:
        doc = heatmap.load(region)
        i1, iy = heatmap.PERIODS.index("1m") + 1, heatmap.PERIODS.index("ytd") + 1
        rows = {s_: r for s_, r in (doc.get("stocks") or {}).items() if s_ in syms}
        if doc.get("day") and rows and not doc.get("unsettled"):
            out["heat"] = {"day": str(doc["day"])[:10], "m1": {s_: r[i1] for s_, r in rows.items() if isinstance(r[i1], (int, float))},
                           "ytd": {s_: r[iy] for s_, r in rows.items() if isinstance(r[iy], (int, float))}}
    except Exception:
        pass
    try:
        out["fin"] = {r["symbol"]: (r.get("net_margin"), r.get("sales_cagr_3y")) for r in screens.load_index(region).get("rows") or []
                      if r.get("symbol") in syms and (r.get("net_margin") is not None or r.get("sales_cagr_3y") is not None)}
    except Exception:
        pass
    try:
        other = "US" if region == "IN" else "IN"
        mine = public_themes.short_label(v.get("label") or "").lower()
        hit = next((e for e in public_themes.entries(other) if e["slug"] == v.get("slug") or public_themes.short_label(e["label"]).lower() == mine), None)
        p = public_themes.payload(hit) if hit else None
        ov = public_themes.view(hit, p) if p else None
        if ov and ov.get("indexable"):
            out["other"] = ov
    except Exception:
        pass
    try:
        links = public_themes.themes_of(region)
        out["multi"] = {s_: len(links[s_]) for s_ in syms if links.get(s_)}
        out["themes_total"] = len({h for xs in links.values() for h, _l, _n in xs})
    except Exception:
        pass
    try:
        from . import pricing
        fx = pricing.usd_inr()
        if not fx.get("fallback"):
            out["fx"] = float(fx["rate"])
    except Exception:
        pass
    return out


def _make(net: str, entry: dict, avoid: list[str] | None = None) -> dict | None:
    from . import public_themes
    p = public_themes.payload(entry)
    if not p:
        return None
    v = public_themes.view(entry, p)
    if not v.get("indexable"):
        return None
    if net == "linkedin":
        return social_post.build(net, v, settings.PUBLIC_SITE_URL, extra=gather(v), avoid=avoid)
    return social_post.build(net, v, settings.PUBLIC_SITE_URL, thread=net == "x" and conf()["x"]["thread"])


def next_post(net: str, today: date | None = None, fresh: bool = False) -> dict | None:
    """The post `net` would send next (kept PREVIEW_FOR seconds for the Admin page; a send builds it afresh)."""
    from . import public_themes
    today = today or datetime.now(IST).date()
    rs = rows()
    key = (net, today.isoformat(), social_post.last_posted(rs, net), len(rs), conf()["x"]["thread"], json.dumps(auth(net).get("account")))
    with _preview_lock:
        hit = _preview.get(net)
        if not fresh and hit and hit[0] == key and _now() - hit[1] < PREVIEW_FOR:
            return hit[2]
    avoid = social_post.recent_insights(rs, net)
    got = social_post.pick(net, public_themes.entries(), rs, today, lambda e: _make(net, e, avoid))
    with _preview_lock:
        _preview[net] = (key, _now(), got)
    return got


def preview_image(post: dict) -> str | None:
    """The next post's image as a data address for Admin's preview (drawn once per preview)."""
    if not post or not isinstance(post.get("card"), dict):
        return None
    if "_png" not in post:
        th = post.get("theme") or {}
        try:
            post["_png"] = "data:image/png;base64," + base64.b64encode(social_card.render(post["card"], th.get("region") or "US",
                                                                                         th.get("label") or "")).decode()
        except Exception:
            post["_png"] = None
    return post["_png"]


def no_post_note(net: str, today: date | None = None) -> str:
    """Why `net` has no next post, in words: no public theme yet, every one posted within REPEAT_DAYS, or none of the rest gives a fit post."""
    from . import public_themes
    today = today or datetime.now(IST).date()
    try:
        entries = public_themes.entries()
    except Exception:
        entries = []
    if not entries:
        return "No public theme page yet: posting starts once a theme is mapped and checked."
    skip = social_post.recent(rows(), net, today)
    left = [e for e in entries if social_post.theme_key(e) not in skip]
    if not left:
        return (f"Every public theme ({len(entries)}) was posted on {NAMES[net]} in the last {social_post.REPEAT_DAYS} days; the next one goes "
                f"once a theme is {social_post.REPEAT_DAYS} days past its post.")
    return (f"None of the {len(left)} public theme{'s' if len(left) != 1 else ''} not posted in the last {social_post.REPEAT_DAYS} days gives a post "
            "yet (its page needs at least two layers and eight checked companies).")


def forget_preview() -> None:
    with _preview_lock:
        _preview.clear()


def daily(net: str, today: date) -> dict | None:
    """The day's post for `net`: sent once; a failed one tried once more RETRY_AFTER later; None when there is nothing to do."""
    day = today.isoformat()
    settle_stale()
    mine = next((r for r in rows() if r.get("net") == net and r.get("kind") == "daily" and r.get("day") == day), None)
    if mine is None:
        if net == "x" and x_capped(today):               # the month's cap: paused until the 1st (Admin → Emails and posts → LinkedIn says so)
            return None
        post = next_post(net, today, fresh=True)
        if not post:                                     # nothing for the owner to do: Admin → Emails and posts → LinkedIn's preview says why
            return None
        row = claim_daily(net, day, post)
        return deliver(row) if row else None
    row = claim_retry(net, day)
    return deliver(row) if row else None


def post_now(net: str) -> dict:
    """Admin's "Post now" (for testing): the next post, sent at once, retried once at once if the network refused it."""
    if not connected(net):
        raise SocialError("The StratLab Company Page isn't connected yet." if net == "linkedin" else f"{NAMES[net]} isn't connected yet.")
    settle_stale()
    if any(r.get("net") == net and r.get("kind") == "manual" and r.get("status") in ("sending", "posted") and _age(r) < MANUAL_GAP
           for r in rows()):
        raise SocialError(f"A test post went to {NAMES[net]} in the last {MANUAL_GAP // 60} minutes: look at it there before sending another.")
    today = datetime.now(IST).date()
    if net == "x" and x_capped(today):
        raise SocialError(x_capped(today))
    post = next_post(net, today, fresh=True)
    if not post:
        raise SocialError(no_post_note(net, today))
    row = _new_row(net, "manual", today.isoformat(), post)
    _update_rows(lambda rs: rs + [row])
    out = deliver(row)
    if out.get("status") == "failed":
        _patch(row["id"], status="sending", attempts=2)
        out = deliver({**out, "status": "sending", "attempts": 2})
    forget_preview()
    return out


# ---------- the daily job ----------
def all_days() -> tuple[int, ...]:
    """The days any network in use posts on (the job wakes on these)."""
    try:
        c = conf()
        return tuple(sorted({d for n in nets() for d in c[n]["days"]}))
    except Exception:
        return RUN_DAYS


def days_text(days) -> str:
    """ "Monday, Wednesday and Friday", "Monday to Saturday", "every day"."""
    ds = sorted(set(days))
    if len(ds) == 7:
        return "every day"
    if len(ds) >= 3 and ds == list(range(ds[0], ds[-1] + 1)):
        return f"{DAY_NAMES[ds[0]]} to {DAY_NAMES[ds[-1]]}"
    names = [DAY_NAMES[d] for d in ds]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def next_run(now: datetime, days=None) -> datetime:
    """The next RUN_AT on a posting day (`days`, else every network's), India time, from `now` (today's when it is still ahead)."""
    days = all_days() if days is None else days
    local = now.astimezone(IST)
    h, m = (int(x) for x in RUN_AT.split(":"))
    for i in range(8):
        d = local.date() + timedelta(days=i)
        at = datetime(d.year, d.month, d.day, h, m, tzinfo=IST)
        if d.weekday() in days and at > local:
            return at
    return local + timedelta(days=1)


def in_window(now: datetime, days=None) -> bool:
    days = all_days() if days is None else days
    local = now.astimezone(IST)
    return local.weekday() in days and RUN_AT <= local.strftime("%H:%M") < RUN_UNTIL


class Job:
    """Sleeps until the next RUN_AT (at most an hour at a time), then one bounded pass per network: post, or retry once, and done."""

    def __init__(self):
        self.status = {"last_run": None, "last_error": None}
        self.lock = threading.Lock()

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="social-posts").start()

    def _loop(self):
        time.sleep(300)                                  # after startup traffic
        while True:
            now = datetime.now(timezone.utc)
            try:
                if leader.leading():
                    self.tick(now)
                    job_status.pass_ended("social", None, self.status)
            except Exception as e:
                job_status.pass_ended("social", clean(e), self.status)
            now = datetime.now(timezone.utc)
            wait = 300.0 if in_window(now) else (next_run(now) - now).total_seconds() + 5
            time.sleep(max(60.0, min(wait, 3600.0)))

    def tick(self, now: datetime) -> dict:
        """One pass: for each network switched on and connected, the day's post (or its one retry) when it is posting time."""
        out: dict = {}
        if not in_window(now) or not self.lock.acquire(blocking=False):
            return out
        try:
            c = conf()
            today = now.astimezone(IST).date()
            for net in nets():
                if not c[net]["enabled"] or not connected(net) or today.weekday() not in c[net]["days"]:
                    continue
                try:
                    got = daily(net, today)
                    if got:
                        out[net] = got.get("status")
                except Exception as e:
                    self.status["last_error"] = clean(e)
                    out[net] = "error"
            self.status["last_run"] = _iso()
        finally:
            self.lock.release()
        return out


job = Job()


# ---------- what Admin reads ----------
def _days_left(a: dict) -> int | None:
    t = a.get("expires_at")
    if not t:
        return None
    return int((float(t) - _now()) // 86400)


def summary() -> list[dict]:
    """For Overview (Needs your attention): per network, whether it is connected and on, when LinkedIn's sign-in ends, a problem, and the
    newest post that failed for good (both tries) or may not have gone out, in the last two days."""
    out = []
    c = conf()
    try:
        rs = rows()
    except Exception:
        rs = []
    since = (datetime.now(IST).date() - timedelta(days=1)).isoformat()
    for net in nets():
        a = auth(net)
        last = next((r for r in reversed(rs) if r.get("net") == net), None)
        bad = last if last and str(last.get("day") or "") >= since and (
            last.get("status") == "unknown" or (last.get("status") == "failed" and int(last.get("attempts") or 1) >= 2)) else None
        p = problem(net)
        out.append({"key": net, "name": NAMES[net], "configured": configured(net), "connected": connected(net),
                    "enabled": c[net]["enabled"], "expires_at": _iso(float(a["expires_at"])) if net == "linkedin" and a.get("expires_at") else None,
                    "days_left": _days_left(a) if net == "linkedin" and a.get("access") else None,
                    "problem": (a.get("broken") and f"{NAMES[net]} turned the stored sign-in down: press Connect {NAMES[net]} again.") or (p or {}).get("text"),
                    "paused": (x_capped() if net == "x" and c[net]["enabled"] else None),
                    "failed": {"at": bad.get("updated") or bad.get("at"), "status": bad.get("status"), "error": bad.get("error"),
                               "day": bad.get("day")} if bad else None})
    return out


def _public_row(r: dict) -> dict:
    parts = r.get("parts") or ([r["first"]] if r.get("first") else [])
    return {"id": r.get("id"), "net": r.get("net"), "name": NAMES.get(str(r.get("net")), r.get("net")), "kind": r.get("kind"),
            "day": r.get("day"), "at": r.get("at"), "updated": r.get("updated"), "theme": (r.get("theme") or {}).get("label"),
            "region": (r.get("theme") or {}).get("region"), "link": r.get("link"), "status": r.get("status"),
            "attempts": int(r.get("attempts") or 1), "url": r.get("url"), "error": r.get("error"), "parts": len(r.get("ids") or []) or len(parts),
            "text": parts[0] if parts else ""}


def admin_view() -> dict:
    """Admin → Emails and posts → LinkedIn: each network (set up, connected as whom, until when, on or off, the next post) and the last SHOW posts."""
    now = datetime.now(timezone.utc)
    cards = []
    s = {x["key"]: x for x in summary()}
    c = conf()
    for net in nets():
        a = auth(net)
        nxt = next_run(now, c[net]["days"])
        when = f"{nxt.strftime('%a')} {nxt.day} {nxt.strftime('%b')}, {nxt.strftime('%I:%M %p').lstrip('0')} IST"
        try:
            preview = next_post(net)
            note = None if preview else no_post_note(net)
        except Exception as e:
            preview, note = None, clean(f"The preview couldn't be built ({e.__class__.__name__}).")
        cards.append({**s[net], "vars": list(VARS[net]), "callback": redirect_uri(net), "scopes": SCOPES[net],
                     "account": (a.get("account") or {}).get("name") if a.get("access") else None,
                     "connected_at": a.get("connected_at") if a.get("access") else None,
                     "renews": net == "x" or bool(a.get("refresh") and float(a.get("refresh_expires_at") or 0) > _now()),
                     "days": list(c[net]["days"]), "schedule": f"{RUN_AT_TEXT} India time, {days_text(c[net]['days'])}",
                     **({"signed_in": signed_in(net), "page": page_of(a) if a.get("access") else None,
                         "pages": [{"id": str(o.get("id")), "name": o.get("name")} for o in (a.get("account") or {}).get("orgs") or []]
                         if a.get("access") else [],
                         "legacy": legacy()} if net == "linkedin" else {}),
                     **({"month": {**x_month(), "cap": c["x"]["cap"], "paused": x_capped(),
                                   "rates": {"link_post": X_COST_LINK_POST, "plain_post": X_COST_PLAIN_POST, "reply": X_COST_REPLY},
                                   "usd_inr": _usd_inr()},
                         "thread": c["x"]["thread"]} if net == "x" else {}),
                     "next": {"at": when, "parts": preview["parts"], "theme": preview["theme"]["label"], "link": preview["link"],
                              "insight": preview.get("insight"), "image": preview_image(preview)} if preview else None,
                     "next_note": note})
    posts = [_public_row(r) for r in reversed(rows())][:SHOW]
    return {"networks": cards, "posts": posts, "vault_ready": vault.ready(), "schedule": f"{RUN_AT_TEXT} India time",
            "offline": offline()}


RUN_AT_TEXT = "9:40 AM"


def _usd_inr() -> float | None:
    try:
        from . import pricing
        return float(pricing.usd_inr()["rate"])
    except Exception:
        return None


# ---------- routes ----------
router = APIRouter(tags=["admin"])


def _net(net: str) -> str:
    if net not in nets():
        err(404, "unknown_network", "Unknown network." + ("" if x_on() else " X is off on this server (SOCIAL_X)."))
    return net


class SwitchReq(BaseModel):
    enabled: bool | None = None
    cap: int | None = None              # X only: posts a month before X posting pauses
    thread: bool | None = None          # X only: the further facts as replies (each a paid call)
    days: list[int] | None = None       # the weekdays it posts on (0 Monday … 6 Sunday)


class PageReq(BaseModel):
    org: str


@router.get("/admin/social")
def admin_social(_=Depends(admin.admin_profile)):
    return admin_view()


@router.post("/admin/social/{net}/connect")
def admin_social_connect(net: str, _=Depends(admin.admin_profile)):
    try:
        return {"url": start(_net(net))}
    except SocialError as e:
        err(400, "not_set_up", str(e))


@router.put("/admin/social/{net}")
def admin_social_switch(net: str, req: SwitchReq, _=Depends(admin.admin_profile)):
    _net(net)
    if req.enabled and not connected(net):
        err(400, "not_connected", "Connect the StratLab Company Page first (and pick it, if you administer several): the switch turns on "
                                  "once the page is connected. StratLab never posts as your own profile." if net == "linkedin" else
            f"Connect {NAMES[net]} first: the switch turns on once it is connected.")
    if (req.cap is not None or req.thread is not None) and net != "x":
        err(400, "x_only", "The monthly cap and replies are X's settings (LinkedIn posting is free).")
    if req.cap is not None and not 0 <= req.cap <= CAP_MAX:
        err(400, "bad_cap", f"The monthly cap is a whole number from 0 to {CAP_MAX}.")
    if req.days is not None and (not req.days or len(req.days) > 7 or any(not 0 <= d <= 6 for d in req.days)):
        err(400, "bad_days", "Pick at least one day of the week.")
    fields = {k: v for k, v in (("enabled", req.enabled), ("cap", req.cap), ("thread", req.thread),
                                ("days", sorted(set(req.days)) if req.days else None)) if v is not None}
    if fields:
        set_conf(net, **fields)
    forget_preview()
    return admin_view()


@router.post("/admin/social/{net}/post-now")
def admin_social_post_now(net: str, _=Depends(admin.admin_profile)):
    _net(net)
    try:
        row = post_now(net)
    except SocialError as e:
        err(400, "not_posted", str(e))
    return {"post": _public_row(row), **admin_view()}


@router.post("/admin/social/{net}/disconnect")
def admin_social_disconnect(net: str, _=Depends(admin.admin_profile)):
    disconnect(_net(net))
    return admin_view()


@router.put("/admin/social/linkedin/page")
def admin_social_page(req: PageReq, _=Depends(admin.admin_profile)):
    """social104: which of the Company Pages the sign-in administers LinkedIn posts as."""
    try:
        choose_page(req.org)
    except SocialError as e:
        err(400, "bad_page", str(e))
    return admin_view()


@router.post("/admin/social/linkedin/legacy/disconnect")
def admin_social_legacy_disconnect(_=Depends(admin.admin_profile)):
    """social104: forget social103's personal LinkedIn sign-in (never used to post since)."""
    forget_legacy()
    return admin_view()


def _back(net: str, result: str) -> RedirectResponse:
    return RedirectResponse(f"{settings.PUBLIC_SITE_URL}/admin/social?{urlencode({'social': net, 'result': result})}", status_code=303,
                            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# The networks send the owner back here (the address set in each app). Protected by the one-time state from start(), which only an admin
# can make (Admin → Emails and posts → LinkedIn → Connect); the code is exchanged here and never reaches the browser's next page.
@router.get("/admin/social/x/callback", include_in_schema=False)
def x_callback(code: str = "", state: str = "", error: str = ""):
    return _back("x", finish("x", code, state, error))


# social104: the Company Page's own LinkedIn app sends the owner back here (the personal sign-in's /admin/social/linkedin/callback is gone)
@router.get("/admin/social/linkedin-page/callback", include_in_schema=False)
def linkedin_page_callback(code: str = "", state: str = "", error: str = ""):
    return _back("linkedin", finish("linkedin", code, state, error))
