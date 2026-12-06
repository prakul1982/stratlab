"""broker148: "Place on Zerodha". The server only hands the page the Kite Publisher app's public key; the person's own browser posts the
basket to Zerodha, who shows each order for them to place. No order is sent to a broker from here."""
from fastapi.testclient import TestClient

from app import main


def _get(monkeypatch, key):
    monkeypatch.setattr(main.settings, "KITE_PUBLISHER_KEY", key)
    main.app.dependency_overrides[main.current_profile] = lambda: {"id": "u1", "plan": "free", "_plan": "free"}
    try:
        return TestClient(main.app).get("/broker/zerodha")
    finally:
        main.app.dependency_overrides.clear()


def test_no_publisher_key_hides_the_button(monkeypatch):
    r = _get(monkeypatch, "")
    assert r.status_code == 200 and r.json()["api_key"] is None


def test_the_key_and_kites_basket_page(monkeypatch):
    v = _get(monkeypatch, " pubkey123 ").json()
    assert v["api_key"] == "pubkey123"
    assert v["basket_url"] == "https://kite.zerodha.com/connect/basket"
    assert v["max_orders"] == 10 and set(v["exchanges"]) == {"NSE", "BSE", "NFO", "BFO"}


def test_signed_out_gets_nothing():
    assert TestClient(main.app).get("/broker/zerodha").status_code in (401, 403)


def test_no_route_places_an_order():
    # the button opens Kite in the person's browser; nothing here may send an order on their behalf
    paths = {getattr(r, "path", "") for r in main.app.routes}
    assert not any(p.startswith("/broker/") and p != "/broker/zerodha" for p in paths)
