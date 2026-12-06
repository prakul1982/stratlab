"""deck139 (LIVE23A-001, still live 6 Dec): the public theme page shows each company at the newest close its page has, compared with the
company's own close in the stored dive, not the dive's newest one (one early-priced company set it for all)."""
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
