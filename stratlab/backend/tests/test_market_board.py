"""My space's market tiles in one read (29 Dec 2026): indices, pairs and goods, a good in rupees from the Indian contract, else the world price at
the dollar of its own day, said so; kept once for everyone; and the person's own choice kept with their layout."""
import pytest

from app import market_board as MB
from tests import world

PRO = world.headers("pro-token")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    MB.forget()
    yield built
    MB.forget()
    built["close"]()


def days(*closes, start=20):
    return [{"t": f"2026-10-{start + i}T00:00:00+05:30", "c": c} for i, c in enumerate(closes)]


def test_one_read_answers_every_tile_and_an_unknown_one_is_left_out(w):
    c = w["client"]
    assert c.get("/watch/board?ids=IN:^NSEI").status_code == 401
    got = c.get("/watch/board?ids=IN:^NSEI,US:^GSPC,FX:USDINR=X,GOOD:GOLD,IN:RELIANCE,GOOD:PLUTONIUM,XX:1", headers=PRO).json()["rows"]
    assert set(got) == {"IN:^NSEI", "US:^GSPC", "FX:USDINR=X", "GOOD:GOLD"}          # a company is no market tile
    for i in ("IN:^NSEI", "US:^GSPC", "FX:USDINR=X"):
        rows = got[i]["candles"]
        assert 5 < len(rows) <= MB.POINTS and rows == sorted(rows, key=lambda r: r["t"]), i
    assert c.get("/watch/board?ids=IN:^NSEI&money=EUR", headers=PRO).status_code == 422


def test_a_good_is_the_indian_contract_else_the_world_price_at_its_own_days_dollar(monkeypatch):
    MB.forget()
    asked = []
    prices = {"MCX:SILVER": days(100.0, 110.0), "CMDTY:SI=F": days(31.1035, 62.207), "CMDTY:PL=F": days(31.1035), MB.DOLLAR: days(80.0, 90.0), "MCX:ZINC": days(270.0, 270.0)}
    monkeypatch.setattr(MB, "_closes", lambda i: asked.append(i) or prices.get(i, []))
    home = MB.board(["GOOD:SILVER"])["GOOD:SILVER"]
    assert home == {"candles": prices["MCX:SILVER"], "unit": "a kg", "currency": "INR"}
    MB.board(["GOOD:SILVER"])
    assert asked == ["MCX:SILVER"]                                                       # kept: the next person asks nothing
    MB.forget()
    prices["MCX:SILVER"] = []
    out = MB.board(["GOOD:SILVER"])["GOOD:SILVER"]
    assert out["world"] is True and [round(r["c"]) for r in out["candles"]] == [80_000, 180_000]
    assert MB.board(["GOOD:PLATINUM"])["GOOD:PLATINUM"]["candles"][0]["c"] == pytest.approx(800.0)     # ten grams
    # in dollars: the world price as it is, and a metal with no world contract here through the dollar
    assert MB.board(["GOOD:SILVER"], "USD")["GOOD:SILVER"] == {"candles": prices["CMDTY:SI=F"], "unit": "an ounce", "currency": "USD"}
    zinc = MB.board(["GOOD:ZINC"], "USD")["GOOD:ZINC"]
    assert zinc["india"] is True and [r["c"] for r in zinc["candles"]] == [270 / 80, 3.0]
    # gold says the world's price beside India's, for the page's own note on the duty between them
    prices.update({"MCX:GOLD": days(80_000.0), "CMDTY:GC=F": days(3110.35)})
    gold = MB.board(["GOOD:GOLD"])["GOOD:GOLD"]
    assert gold["candles"][-1]["c"] == 80_000 and "world" not in gold and round(gold["world_price"]) == 80_000
    # neither feed: said as none, never made up, and asked again next time
    prices.clear(); MB.forget()
    assert MB.board(["GOOD:ALUMINIUM", "GOOD:COPPER"]) == {"GOOD:ALUMINIUM": None, "GOOD:COPPER": None}


def test_the_days_candle_stands_on_the_contracts_last_price():
    from datetime import datetime, timezone

    class P:
        def ltp(self, inst):
            return 123.0
    bars = [{"t": "2026-10-26T00:00:00+05:30", "c": 100.0}, {"t": "2026-10-27T00:00:00+05:30", "c": 101.0}]
    at = lambda d, h: datetime(2026, 10, d, h, tzinfo=timezone.utc)
    assert MB._live(P(), {}, bars, at(28, 6))[-1] == {"t": "2026-10-28T00:00:00+05:30", "c": 123.0} and len(MB._live(P(), {}, bars, at(28, 6))) == 3
    assert [b["c"] for b in MB._live(P(), {}, bars, at(27, 6))] == [100.0, 123.0]
    assert MB._live(P(), {}, bars, at(28, 1)) is bars                                    # before the open the last close stands


def test_the_persons_own_tiles_are_kept_with_the_layout(w):
    c = w["client"]
    mine = {"order": ["markets"], "hidden": [], "wide": [], "tiles": {"ids": ["IN:^NSEI", "GOOD:COPPER"], "over": "week", "money": "USD"}}
    assert c.put("/me/prefs", headers=PRO, json={"mine": mine}).json()["prefs"]["mine"] == mine
    assert c.get("/me", headers=PRO).json()["prefs"]["mine"]["tiles"]["over"] == "week"
    assert c.put("/me/prefs", headers=PRO, json={"mine": {**mine, "tiles": {"ids": ["X"] * 13}}}).status_code == 422
