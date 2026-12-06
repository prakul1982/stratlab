"""deck139 (LIVE23A-001, still live 6 Dec): the public theme page shows each company at the newest close its page has, compared with the
company's own close in the stored dive, not the dive's newest one (one early-priced company set it for all)."""
import pytest

from app import public_themes, screens


def test_each_company_moves_to_its_pages_newer_close(monkeypatch):
    dive = {"as_of": "2026-12-04", "layers": [{"companies": [
        {"symbol": "NVDA", "name": "NVIDIA Corp", "cap": 3630000.0, "price_at": "2026-12-03"},
        {"symbol": "EARLY", "name": "Early Co", "cap": 1000.0, "price_at": "2026-12-04"}]}]}
    rows = [{"symbol": "NVDA", "market_cap": 3350000.0, "price_at": "2026-12-04"},
            {"symbol": "EARLY", "market_cap": 999.0, "price_at": "2026-12-04"}]
    monkeypatch.setattr(public_themes, "_dive", lambda region, name, p: dive)
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": rows})
    p = {"sector": "Semis", "value_chain": [{"layer": "Fabless", "companies": [
        {"ticker": "NVDA", "name": "NVIDIA Corp", "verified": True, "what": "NVIDIA designs chips"},
        {"ticker": "EARLY", "name": "Early Co", "verified": True, "what": "Early designs chips"}]}]}
    got = public_themes.view({"region": "US", "name": "Semis", "label": "Semis", "slug": "semis"}, p)
    caps = {c["symbol"]: c["cap_v"] for v in got["layers"] for c in v["companies"]}
    assert caps["NVDA"] == 3350000.0                     # before: 3,630,000 (its 3 Dec value), the dive's newest day being 4 Dec
    assert caps["EARLY"] == 1000.0                       # same close as its dive row: the dive's own value stays
    assert got["prices"] == "2026-12-04" and got["prices_older"] == 0


def test_index_newer_without_own_days_keeps_the_old_rule(monkeypatch):
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": [{"symbol": "A", "market_cap": 5.0, "price_at": "2026-12-04"}]})
    assert public_themes._index_newer("US", "2026-12-04") == {}
    assert public_themes._index_newer("US", "2026-12-03") == {"A": (5.0, "2026-12-04")}
    assert public_themes._index_newer("US", "2026-12-04", {"A": "2026-12-03"}) == {"A": (5.0, "2026-12-04")}
    assert public_themes._index_newer("US", None) == {}


def test_stall_watch_says_when_the_process_stood_still(monkeypatch, capsys):
    import faulthandler
    from app import memguard
    armed = []
    monkeypatch.setattr(faulthandler, "dump_traceback_later", lambda *a, **k: armed.append(a[0]))
    monkeypatch.setattr(faulthandler, "cancel_dump_traceback_later", lambda: None)
    t = {"now": 0.0}
    waits = iter([1.0, 9.0, 1.0] + [9.0] * 10)
    memguard.stall_watch(clock=lambda: t["now"], sleep=lambda s: t.__setitem__("now", t["now"] + next(waits)), runs=13)
    out = capsys.readouterr().out
    assert out.count("stood still") == memguard.STALL_DUMPS                 # at most four an hour
    assert "stood still 8.0s" in out and armed[0] == memguard.STALL_S


def test_an_accepted_token_is_served_at_once_and_checked_again_behind(monkeypatch):
    """Before: every request after a token's 15 s waited on the sign-in service (the live /me 4.8 s)."""
    import base64
    import json as _json
    import threading
    import time as _time
    from fastapi import HTTPException
    from app import auth
    exp = int(_time.time()) + 3600
    tok = "h." + base64.urlsafe_b64encode(_json.dumps({"exp": exp}).encode()).decode().rstrip("=") + ".s"
    assert auth._expires(tok) == exp and auth._expires("junk") == 0.0
    auth._cache.clear()
    auth._rejected.clear()
    auth._cache[tok] = (_time.time() - 1, "u1", "a@b.c", True, "google")      # checked earlier, its 15 s over
    calls, done = [], threading.Event()

    def refuse(token, now):
        calls.append(token)
        auth._rejected[token] = now + 60
        done.set()
        raise HTTPException(401, {"code": "login_required"})
    monkeypatch.setattr(auth, "_verify", refuse)
    monkeypatch.setattr(auth.db, "cached_profile", lambda uid, email: {"id": uid, "email": email, "plan": "free"})
    monkeypatch.setattr(auth, "effective_plan", lambda p: "free")
    monkeypatch.setattr(auth, "access_plan", lambda p: "free")
    from app import admin, pro_trial
    monkeypatch.setattr(admin, "is_admin", lambda p: False)
    monkeypatch.setattr(pro_trial, "safe_start", lambda p: None)
    got = auth.current_profile(f"Bearer {tok}")
    assert got["id"] == "u1"                                          # served from the earlier check, no wait
    assert done.wait(5) and calls == [tok]                           # asked again behind the request
    with pytest.raises(HTTPException) as e:                          # refused by the service: refused from the next request on
        auth.current_profile(f"Bearer {tok}")
    assert e.value.status_code == 401
    auth._cache.clear()
    auth._rejected.clear()


def test_an_expired_token_still_waits_for_the_service(monkeypatch):
    import time as _time
    from fastapi import HTTPException
    from app import auth
    auth._cache.clear()
    auth._rejected.clear()
    auth._cache["old.e30.s"] = (_time.time() - 1, "u1", "a@b.c", True, "google")      # no exp claim: not served from the cache
    monkeypatch.setattr(auth, "_verify", lambda token, now: (_ for _ in ()).throw(HTTPException(401, {"code": "login_required"})))
    with pytest.raises(HTTPException):
        auth.current_profile("Bearer old.e30.s")
    auth._cache.clear()
    auth._rejected.clear()


def test_a_read_says_a_big_move_since_it_was_written():
    from datetime import datetime, timezone
    from app.intel import ai
    gen = datetime(2026, 12, 2, 12, tzinfo=timezone.utc).timestamp()
    bars = [{"t": "2026-12-01", "c": 150.0}, {"t": "2026-12-02", "c": 150.57}, {"t": "2026-12-03", "c": 150.6}, {"t": "2026-12-04", "c": 138.81}]
    assert ai.moved_since({"generated_at": gen}, bars) == {"pct": -7.8, "from": "2026-12-02", "to": "2026-12-04"}
    small = bars[:3] + [{"t": "2026-12-04", "c": 148.0}]
    assert ai.moved_since({"generated_at": gen}, small) is None                      # under 5%: nothing said
    assert ai.moved_since({"generated_at": gen}, bars[:2]) is None                   # no close since it was written
    assert ai.moved_since({}, bars) is None


def test_an_expired_theme_page_is_served_while_it_is_built_again(monkeypatch):
    import threading
    from app import public_themes as P
    P._pages.clear() if hasattr(P._pages, "clear") else None
    P._stale.clear()
    built = []
    done = threading.Event()

    def build():
        built.append(1)
        if len(built) > 1:
            done.set()
        return f"page {len(built)}"
    assert P._kept("t:x", build) == "page 1"               # first ask: waits for its build
    P._pages.set("t:x", "page 1", -1)                       # its ten minutes over
    assert P._kept("t:x", build) == "page 1"               # served at once
    assert done.wait(5)
    import time
    for _ in range(50):
        if P._pages.get("t:x") == "page 2":
            break
        time.sleep(0.05)
    assert P._pages.get("t:x") == "page 2" and P._stale["t:x"] == "page 2"
