"""Supabase login check. The frontend sends the Supabase access token as a Bearer token."""
import threading
import time
from fastapi import Header, HTTPException

from . import db
from .flight import Flights
from .plans import access_plan, effective_plan, view_as_of

_cache: dict[str, tuple[float, str, str, bool, str | None]] = {}     # token -> (until, id, email, verified, sign-in method)
_rejected: dict[str, float] = {}          # tokens the sign-in service just refused, until when
_lock = threading.Lock()
TOKEN_TTL = 15                            # seconds a checked token is trusted: "Sign out everywhere" takes effect this soon
# deck139 (the owner, 6 Dec: "the app looks very slow"; the live logs: /me 4.8 s, every call of the page waiting on one sign-in check): once
# the sign-in service has accepted a token, a request after its TOKEN_TTL is served at once with what that check said, and the check is asked
# again behind it (one at a time per token, RECHECK_MAX in all); the token's own expiry still ends it. A token the service then refuses is
# refused from the next request on, so "Sign out everywhere" still takes effect within seconds.
RECHECK_MAX = 64
_rechecking: set[str] = set()


def _unreachable(e: Exception) -> bool:
    """A sign-in check that failed because the service couldn't be reached, not because the token is bad."""
    try:
        from supabase_auth.errors import AuthApiError, AuthRetryableError
    except ImportError:                              # older client names
        return False
    if isinstance(e, AuthRetryableError):
        return True
    if isinstance(e, AuthApiError):          # a refusal of the token is a 4xx; rate limits (429) and server errors (5xx) are the service struggling
        return (getattr(e, "status", 0) or 0) >= 429
    import httpx
    return isinstance(e, (httpx.TransportError, ConnectionError, TimeoutError))


_flights = Flights()


def _unavailable() -> HTTPException:
    return HTTPException(503, {"code": "auth_unavailable", "message": "Sign-in isn't answering right now. "
                                                                      "You're still signed in; try again in a minute."})


def _verify(token: str, now: float) -> tuple[str, str | None, bool, str | None]:
    """Ask the sign-in service about a token: (user id, email, proven by Google, how they signed in), kept for TOKEN_TTL.
    A token it refuses is remembered as refused for a minute."""
    try:
        user = db.sb().auth.get_user(token).user
    except Exception as e:
        if _unreachable(e):                     # the sign-in service is down: don't tell people they're signed out
            raise _unavailable() from None
        user = None
    if not user:
        with _lock:
            if len(_rejected) > 20000:
                _rejected.clear()
            _rejected[token] = now + 60
        raise HTTPException(401, {"code": "login_required", "message": "Your session expired. Sign in again."})
    uid, email = user.id, user.email
    # only an address proven by Google sign-in is trusted for admin access: Supabase's own email sign-up can be
    # called by anyone with the public key, and whether it confirms addresses is a dashboard setting
    meta = getattr(user, "app_metadata", None) or {}
    providers = set(meta.get("providers") or []) | {meta.get("provider")}
    verified = bool(getattr(user, "email_confirmed_at", None)) and "google" in providers
    method = meta.get("provider") or next((p for p in meta.get("providers") or [] if p), None)   # how they signed in, for Account
    with _lock:
        if len(_cache) > 5000:
            _cache.clear()
        _cache[token] = (now + TOKEN_TTL, uid, email, verified, method)
    return uid, email, verified, method


def _claims(token: str) -> dict:
    """What a token says about itself, {} when it can't be read. Only for a token the sign-in service has accepted."""
    import base64
    import json
    try:
        part = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
        return claims if isinstance(claims, dict) else {}
    except Exception:
        return {}


def _expires(token: str) -> float:
    """The token's own expiry (its "exp" claim), 0 when it can't be read."""
    try:
        return float(_claims(token).get("exp") or 0)
    except (TypeError, ValueError):
        return 0.0


def _by_code(token: str) -> bool:
    """This session was opened with the code or link sent to its email address, so the person reads that inbox (Release 225: they were
    asked to confirm it once more, and until then their alerts went nowhere). The sign-in service writes how ("amr") into the token."""
    how = _claims(token).get("amr")
    return any(isinstance(x, dict) and x.get("method") in ("otp", "magiclink") for x in (how if isinstance(how, list) else []))


def _recheck(token: str) -> None:
    """Ask the sign-in service about an accepted token again, behind the request (see RECHECK_MAX)."""
    with _lock:
        if token in _rechecking or len(_rechecking) >= RECHECK_MAX:
            return
        _rechecking.add(token)

    def run():
        try:
            _verify(token, time.time())
        except HTTPException as e:
            if e.status_code == 401:
                with _lock:
                    _cache.pop(token, None)
        except Exception as e:
            print("auth: token re-check failed:", type(e).__name__, str(e)[:120])
        finally:
            with _lock:
                _rechecking.discard(token)
    threading.Thread(target=run, daemon=True, name="auth-recheck").start()


# auth141 (LIVE24 B, 6 Dec: the first page after signing in took up to 14 s, its dozen calls waiting on one round trip to the sign-in
# service): a token is checked here first, against the sign-in service's published signing keys (its JWKS, read once an hour): signature,
# expiry, audience and issuer. A token that passes is served at once and asked about again behind the request (_recheck), so a session
# signed out everywhere is refused from the next request on, as before. Anything that can't be checked here (no keys, another algorithm,
# a bad signature) goes to the sign-in service as before. "verified" (trusted for admin) needs Google as the sign-in, from the token's
# app_metadata, which only the sign-in service can write.
LOCAL_ALGS = ("ES256", "RS256")
_jwks: list = [None]


def _jwks_client():
    from .config import settings
    if _jwks[0] is None and settings.SUPABASE_URL:
        import jwt
        _jwks[0] = jwt.PyJWKClient(settings.SUPABASE_URL.rstrip("/") + "/auth/v1/.well-known/jwks.json", cache_keys=True,
                                   lifespan=3600, timeout=5)
    return _jwks[0]


def _local(token: str):
    """(user id, email, proven by Google, how they signed in) for a token whose signature checks against the published keys; None
    when it can't be checked here."""
    try:
        import jwt
        from .config import settings
        client = _jwks_client()
        if client is None or jwt.get_unverified_header(token).get("alg") not in LOCAL_ALGS:
            return None
        key = client.get_signing_key_from_jwt(token).key
        c = jwt.decode(token, key, algorithms=list(LOCAL_ALGS), audience="authenticated",
                       issuer=settings.SUPABASE_URL.rstrip("/") + "/auth/v1", options={"require": ["exp", "sub", "iss", "aud"]})
    except Exception:
        return None
    if c.get("role") != "authenticated" or c.get("is_anonymous"):
        return None
    meta = c.get("app_metadata") or {}
    providers = set(meta.get("providers") or []) | {meta.get("provider")}
    method = meta.get("provider") or next((p for p in meta.get("providers") or [] if p), None)
    return str(c["sub"]), c.get("email"), "google" in providers and bool(c.get("email")), method


def warm_keys() -> None:
    """Read the published signing keys once at start, so the first sign-in after a deploy doesn't wait for them."""
    try:
        client = _jwks_client()
        if client is not None:
            client.get_jwk_set()
    except Exception as e:
        print("auth: signing keys not read yet:", str(e)[:120])


def forget_user(uid: str) -> None:
    """A closed account's sign-in tokens are refused from now on, not after the TOKEN_TTL a checked token is trusted (so a
    request already carrying one can't make the account's profile again)."""
    until = time.time() + 600
    with _lock:
        for token in [t for t, v in _cache.items() if v[1] == uid]:
            _cache.pop(token, None)
            _rejected[token] = until


def current_profile(authorization: str | None = Header(None), x_view_as: str | None = Header(None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, {"code": "login_required", "message": "Sign in to continue."})
    token = authorization.split(" ", 1)[1].strip()
    now = time.time()
    with _lock:
        hit = _cache.get(token)
        bad = _rejected.get(token)
    if bad and bad > now:                           # the same made-up or expired token again: no sign-in service call
        raise HTTPException(401, {"code": "login_required", "message": "Your session expired. Sign in again."})
    if hit and hit[0] > now:
        uid, email, verified, method = hit[1], hit[2], hit[3], hit[4]
    elif hit and now < _expires(token):
        uid, email, verified, method = hit[1], hit[2], hit[3], hit[4]
        _recheck(token)                             # served at once; the service is asked again behind this request
    else:
        # a page opens with a dozen calls at once, each carrying the same token: one of them asks the sign-in service and
        # the others wait for its answer, rather than every one asking (R9R-010: 17 calls, each with its own check)
        with _flights.hold(token) as flight:
            if flight.get("down"):              # the check these calls were waiting on found the service unreachable: no wait of their own
                raise _unavailable()
            with _lock:
                hit, bad = _cache.get(token), _rejected.get(token)
            if bad and bad > time.time():
                raise HTTPException(401, {"code": "login_required", "message": "Your session expired. Sign in again."})
            local = None if (hit and hit[0] > time.time()) else _local(token)
            if hit and hit[0] > time.time():
                uid, email, verified, method = hit[1], hit[2], hit[3], hit[4]
            elif local:
                uid, email, verified, method = local
                with _lock:
                    if len(_cache) > 5000:
                        _cache.clear()
                    _cache[token] = (now + TOKEN_TTL, uid, email, verified, method)
                _recheck(token)                     # the sign-in service is asked behind this request (a session signed out everywhere)
            else:
                try:
                    uid, email, verified, method = _verify(token, now)
                except HTTPException as e:
                    flight["down"] = e.status_code == 503
                    raise
    profile = db.cached_profile(uid, email)
    profile["_paid_plan"] = effective_plan(profile)     # what they pay for: billing reads this, never the "View as" plan
    # the profile keeps the address from sign-up; trust it only while it's still the one Google just proved
    same = (profile.get("email") or "").strip().lower() == (email or "").strip().lower()
    profile["_email_verified"] = verified and same                  # Google only: what admin access rests on
    profile["_email_proven"] = same and (verified or _by_code(token))     # their own inbox: where letters and alerts may go
    profile["_signed_in_with"] = method if isinstance(method, str) else None
    # the site owner uses every feature (what they pay for is unchanged); only a Google-proved admin address counts
    from . import admin
    owner = admin.is_admin(profile)
    if owner:
        try:
            admin.remember_owner(profile)       # so background jobs know the owner too (plans.access_plan)
        except Exception as e:
            print("owner record failed:", str(e)[:160])
    # "View as": the owner, and nobody else, can see the app as Free, Basic or Pro (the X-View-As header). It is ignored
    # for every other account, so it can't be used to look at paid features; access_plan honours it first.
    if owner and (seen := view_as_of(x_view_as)):
        profile["_view_as"] = seen
    if same and not owner:                        # the address the sign-in just proved (Google, or the emailed code)
        from . import pro_trial
        pro_trial.safe_start(profile)             # auto105: a new account's 7-day Pro trial, once per mailbox (pro_trial.py)
    profile["_plan"] = access_plan(profile)       # Pro for everyone during the launch offer
    if owner and not profile.get("_view_as"):
        profile["_plan"] = "pro"
    return profile
