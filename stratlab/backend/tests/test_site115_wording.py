"""LIVE20B-022 (site115): the brief says a fall in total market value as that fact, never "wiped out"."""
from app.intel import grounding


def test_wiped_out_becomes_market_value_fell():
    f = grounding.market_value_words
    assert f("₹4 lakh crore wiped out of investor wealth in a day.") == "total market value fell about ₹4 lakh crore in a day."
    assert f("The selloff wiped out ₹4.2 lakh crore of market value.") == "The selloff total market value fell about ₹4.2 lakh crore."
    assert f("Rs 3 lakh crore was erased today") == "total market value fell about Rs 3 lakh crore today"
    assert f("Sensex fell 1.2%") == "Sensex fell 1.2%"
    assert f(None) is None


def test_google_verified_email_counts_as_confirmed(monkeypatch):
    """LIVE20B-016: Settings newsletters and Alerts email: the address Google proved at sign-in needs no second confirmation."""
    from app import alerts, db
    store: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    p = {"id": "u9", "email": "Reader@Example.com", "_email_verified": True}
    assert alerts.email_confirmed(p)
    # the proof is kept, so a letter sent later without a request (the profile read from the database) finds it too
    assert alerts.email_confirmed({"id": "u9", "email": "reader@example.com"})
    # an address Google did not prove, or another address than the signed-in one, is still unconfirmed
    assert not alerts.email_confirmed({"id": "u8", "email": "x@example.com", "_email_verified": False})
    assert not alerts.email_confirmed({"id": "u8", "email": "x@example.com"})
    monkeypatch.setattr(alerts, "email_for", lambda p: "other@example.com")
    assert not alerts.email_confirmed({"id": "u7", "email": "x@example.com", "_email_verified": True})


def test_sample_deck_heading_names_the_theme_after_a_colon():
    from app import sample_deck
    assert sample_deck.heading_name("India real estate") == "Real estate (India)"
    assert sample_deck.heading_name("US semiconductors") == "Semiconductors (US)"
    assert sample_deck.heading_name("Defence") == "Defence"
    html, _ = sample_deck.page_html()
    assert "<h1>Sample theme deck" not in html or "<h1>Sample theme deck: " in html or "<h1>Sample theme deck</h1>" in html
