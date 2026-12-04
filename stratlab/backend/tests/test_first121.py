"""Release 107 (first121): the first-visit try-out names its rules in plain words (the buttons on /new)."""
from app import guest_try


def test_every_rule_has_a_plain_label_and_options_carry_it():
    assert set(guest_try.PLAIN) == set(guest_try.IDEAS)
    o = guest_try.options()
    assert 3 <= len(o["ideas"]) <= 4
    assert all(i["plain"] and i["text"] for i in o["ideas"])
    assert o["instruments"][0]["id"] == "IN:RELIANCE"          # an NSE stock is the default
    for i in o["ideas"]:
        assert not any(w in i["plain"].lower() for w in ("buy", "beat the market", "returns you"))
