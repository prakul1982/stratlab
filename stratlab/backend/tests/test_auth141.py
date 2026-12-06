"""auth141: a sign-in token is checked against the sign-in service's published keys first (no round trip), and asked about again behind
the request; a token that can't be checked here goes to the sign-in service as before."""
import threading
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from app import auth
from app.config import settings

URL = "https://example.supabase.co"


class Keys:
    def __init__(self, key):
        self.key = key

    def get_signing_key_from_jwt(self, token):
        return type("K", (), {"key": self.key})()


@pytest.fixture
def signed(monkeypatch):
    priv = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(settings, "SUPABASE_URL", URL)
    monkeypatch.setattr(auth, "_jwks", [Keys(priv.public_key())])
    auth._cache.clear()
    auth._rejected.clear()

    def make(**over):
        claims = {"sub": "u1", "email": "a@b.c", "aud": "authenticated", "iss": URL + "/auth/v1", "role": "authenticated",
                  "exp": int(time.time()) + 3600, "app_metadata": {"provider": "google", "providers": ["google"]}, **over}
        return jwt.encode(claims, priv, algorithm="ES256")
    yield make
    auth._cache.clear()
    auth._rejected.clear()


def test_a_signed_token_is_read_here(signed):
    assert auth._local(signed()) == ("u1", "a@b.c", True, "google")
    assert auth._local(signed(app_metadata={"provider": "email", "providers": ["email"]}))[2] is False      # admin needs Google
    assert auth._local(signed(exp=int(time.time()) - 10)) is None                  # expired
    assert auth._local(signed(aud="other")) is None
    assert auth._local(signed(iss="https://evil.example/auth/v1")) is None
    assert auth._local(signed(role="anon")) is None
    other = ec.generate_private_key(ec.SECP256R1())
    forged = jwt.encode({"sub": "u1", "aud": "authenticated", "iss": URL + "/auth/v1", "role": "authenticated",
                         "exp": int(time.time()) + 60}, other, algorithm="ES256")
    assert auth._local(forged) is None                                            # signed with another key
    assert auth._local("pro-token") is None


def test_the_first_request_needs_no_round_trip_and_is_checked_behind(signed, monkeypatch):
    calls, done = [], threading.Event()

    def service(token, now):
        calls.append(token)
        auth._rejected[token] = now + 60
        done.set()
        raise HTTPException(401, {"code": "login_required"})
    monkeypatch.setattr(auth, "_verify", service)
    monkeypatch.setattr(auth.db, "cached_profile", lambda uid, email: {"id": uid, "email": email, "plan": "free"})
    monkeypatch.setattr(auth, "effective_plan", lambda p: "free")
    monkeypatch.setattr(auth, "access_plan", lambda p: "free")
    from app import admin, pro_trial
    monkeypatch.setattr(admin, "is_admin", lambda p: False)
    monkeypatch.setattr(pro_trial, "safe_start", lambda p: None)
    tok = signed()
    assert auth.current_profile(f"Bearer {tok}")["id"] == "u1"             # served from the signature check
    assert done.wait(5) and calls == [tok]                                 # the sign-in service asked behind it
    with pytest.raises(HTTPException) as e:                                # signed out everywhere: refused from the next request on
        auth.current_profile(f"Bearer {tok}")
    assert e.value.status_code == 401
