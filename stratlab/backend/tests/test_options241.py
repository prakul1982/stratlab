"""Release 241: the options builder's picture is drawn on an index's kept chain, live feed or not, and reads nothing outside."""
import pytest

from app import main
from app import positioning as P
from app.options.recorded import lot_from_oi
from tests.test_review_db1 import AT, offline, recording  # noqa: F401  (the fixture)


def test_the_kept_chain_has_the_strikes_both_sides_their_quotes_and_the_model(offline):  # noqa: F811
    ch = offline.get("/options/kept", params={"underlying": "NIFTY"}).json()
    assert ch["recorded"] and ch["as_of"] == AT.isoformat(timespec="minutes") and ch["lot"] == 65 and ch["atm"] == 22600
    assert 21 < len(ch["rows"]) <= 31                        # further out than the builder's own chain: an iron fly's wings are eight strikes away
    assert ch["rows"][len(ch["rows"]) // 2]["ce"]["bid"] > 0 and ch["model"]["t"] > 0


def test_the_live_feed_is_never_asked(offline, monkeypatch):  # noqa: F811
    monkeypatch.setattr(main.options_data, "ready", lambda: True)
    for f in ("chain", "quotes", "contracts", "spot"):
        monkeypatch.setattr(main.options_data, f, lambda *a, **k: pytest.fail("read the live feed"))
    assert offline.get("/options/kept", params={"underlying": "NIFTY", "expiry": "month"}).json()["rows"]


def test_an_underlying_with_no_recording_answers_with_no_rows_and_a_bad_name_is_refused(offline, monkeypatch):  # noqa: F811
    for name in ("RELIANCE", "BANKNIFTY"):
        got = offline.get("/options/kept", params={"underlying": name})
        assert got.status_code == 200 and got.json()["rows"] == [] and got.json()["spot"] is None
    assert offline.get("/options/kept", params={"underlying": "../x"}).status_code == 400
    assert offline.get("/options/kept", params={"expiry": "someday"}).status_code == 400

    def down(*a, **k):
        raise RuntimeError("the store is down")
    monkeypatch.setattr(P, "recorded_chain", down)
    assert offline.get("/options/kept", params={"underlying": "NIFTY"}).json()["rows"] == []


def test_one_odd_strike_does_not_change_the_lot_read_off_the_open_interest():
    rows = recording()["chain"]
    assert lot_from_oi(rows) == 65
    odd = [list(r) for r in rows]
    odd[3][4] = 65 * 40 + 5                                # 24 Dec 2026: one strike's odd quantity had NIFTY's lot read as 5
    assert lot_from_oi(odd) == 65
    # every strike odd: nothing to read a lot from
    assert lot_from_oi([[k, 1, 1, 1, 7 * k + 1, 1, 1, 1, 11 * k + 2] for k in range(1, 12)]) is None
