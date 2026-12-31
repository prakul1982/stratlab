"""ov, round 30: two peers' losses said to be "the profit of each", and an entry's line left with the comma that closed the seat it no longer names."""
from types import SimpleNamespace as N

import pytest

from app import what_it_does as W
from app.company_engine.docs.sections import market
from app.intel import theme_data
from app.theme_engine.contracts import FigureValue


@pytest.mark.parametrize("margins, said", [((-136.2, -136.1), "The net result of each is an unusual share"), ((72.7, 69.3), "The profit of each is an unusual share"),
                                           ((-136.2, 69.3), "The net result of each is an unusual share"), ((-136.2,), "Its net result is an unusual share"),
                                           ((72.7,), "Its profit is an unusual share")])
def test_peers_that_lost_money_are_not_said_to_have_a_profit(monkeypatch, margins, said):
    """Ladderup Finance: Salem Erode at −136.2% and TruCap at −136.1%, "The profit of each is an unusual share of its revenue"."""
    peers = {f"P{i}": N(figures={"net_margin": FigureValue(key="net_margin", value=v, unit="%", state="check", flags=["not_reconciled", "not reconciled: " + theme_data.NO_EBITDA])})
             for i, v in enumerate(margins)}
    monkeypatch.setattr(market.R, "out_of_median", lambda m, k: list(peers))
    monkeypatch.setattr(market.R, "peer", lambda m, s: peers[s])
    monkeypatch.setattr(market, "usable", lambda ctx, ref: True)
    monkeypatch.setattr(market.H, "short_name", lambda m, s: s)
    assert said in "".join(x["text"] for x in market._left_out(N(model=None, lender=False, insurer=False), ["net_margin"]))


@pytest.mark.parametrize("line, short", [
    ("BWX Technologies, Inc. is an American company based in Lynchburg, Virginia, that supplies nuclear components and fuel internationally.",
     "BWX Technologies, Inc. is an American company that supplies nuclear components and fuel internationally."),
    ("Nucor Corp is an American company based in Charlotte, North Carolina, that produces steel and related products.",
     "Nucor Corp is an American company that produces steel and related products."),
])
def test_a_line_without_its_seat_is_without_the_seats_comma(line, short):
    assert W.short_of_seat(line, line.split(" is ")[0]) == short


def test_a_comma_that_belongs_to_the_line_stays():
    assert W._cut(W._ADDS[1], "It is a bank based in Pune, India, with branches in the west, that lends to farms") == "It is a bank, with branches in the west, that lends to farms"
