"""30 Dec 2026, the X-ray as approved: more indices to hold a return against, from when each can be, and the PDF report drawn from the page's own answers."""
import pytest

from app import xray as X, xray_line as L, xray_pdf as P
from app.theme_engine.layout.scene import Text, label_overlaps
from tests.test_xray_line import DAYS, DIVS, INDEX, ITEMS, TRADES, VIEW, chart

SYMS = {s: INDEX for m in X.CHOICES.values() for _k, _n, s, _g in m if s}


def charts(region, sym, rng):
    if sym == "^CNXMETAL":            # its closes begin after the first buy
        return {"candles": [{"t": d, "c": c} for d, c in list(zip(DAYS, INDEX))[2:]]}
    return {"candles": [{"t": d, "c": c} for d, c in zip(DAYS, SYMS[sym])]} if sym in SYMS and sym != "^CRSLDX" else chart(region, sym, rng)


def built(vs="", fd=None, level="pro", **k):
    return X.build(level, k.get("view", VIEW), k.get("items", ITEMS), {}, TRADES, DIVS, charts, {"Large": {"A"}}, now="2026-06-01", vs=vs, fd=fd)


def test_what_is_picked_keeps_the_lists_order_and_the_usual_ones_stand_when_nothing_is():
    assert [k for k, *_ in X.picks("", "IN")] == ["nifty50", "nifty500"] and [k for k, *_ in X.picks(None, "US")] == ["sp500"]
    assert X.picks("fd,gold,nope,sensex", "IN", 7.25) == [("sensex", "SENSEX", "^BSESN"), ("gold", "Gold", "GOLDBEES"), ("fd", "Fixed deposit, 7.25%", "")]
    assert [k for k, *_ in X.picks("dow,nasdaq", "IN")] == ["nifty50"], "only US ones picked: India keeps its first"
    assert [k for k, *_ in X.picks("dow,nasdaq", "US")] == ["nasdaq", "dow"]
    keys = [k for m in X.CHOICES.values() for k, *_ in m]
    assert len(keys) == len(set(keys)) == 17


def test_a_deposit_earns_its_own_rate_on_any_cash_flows():
    b = built("fd", 7.25)["xirr"]["india"]
    assert b["index"][0]["name"] == "Fixed deposit, 7.25%" and b["index"][0]["xirr"] == pytest.approx(0.0725, abs=2e-5)
    assert b["index"][0]["gap_pp"] == round((b["xirr"] - 0.0725) * 100, 1)
    line = L.against("pro", VIEW, ITEMS, {}, TRADES, DIVS, charts, now="2026-06-01", vs="fd", fd=7.25)
    assert line["days"] == DAYS, "a deposit has no trading days of its own"
    assert line["index"][0]["values"][-1] == X.index_twin([(DAYS[0], -1000), (DAYS[3], -1100), (DAYS[4], 200)], X.deposit(7.25, DAYS[0], DAYS[5]), DAYS[5])["end_value"]


def test_an_index_whose_closes_begin_after_the_first_buy_says_from_when_and_gives_no_figure():
    got = {i["key"]: i for i in built("nifty50,metal")["xirr"]["india"]["index"]}
    assert got["metal"]["xirr"] is None and got["metal"]["gap_pp"] is None and got["metal"]["starts"] == DAYS[2] and got["metal"]["available"]
    assert got["nifty50"]["xirr"] is not None and "starts" not in got["nifty50"]
    line = L.against("pro", VIEW, ITEMS, {}, TRADES, DIVS, charts, now="2026-06-01", vs="nifty50,metal")
    assert [i["key"] for i in line["index"]] == ["nifty50"], "no line for it either"
    late = L.against("pro", VIEW, ITEMS, {}, TRADES, DIVS, charts, now="2026-06-01", vs="nifty50,metal", start=DAYS[2])
    assert [i["key"] for i in late["index"]] == ["nifty50", "metal"], "a part of the time it reaches is compared"
    assert X.begins([("2026-01-12", 5.0)], "2026-01-05") is None and X.begins([("2026-01-16", 5.0)], "2026-01-05") == "2026-01-16"


def test_a_stray_close_in_the_new_unit_is_left_out_and_a_real_fall_stays():
    assert X.steady([("a", 33.6), ("b", 0.34), ("c", 0.34), ("d", 33.65)]) == [("a", 33.6), ("d", 33.65)]
    crash = [("a", 100.0), ("b", 60.0), ("c", 31.0), ("d", 30.0), ("e", 29.0)]
    assert X.steady(crash) == crash
    split = [("a", 100.0), ("b", 10.0), ("c", 10.0), ("d", 10.0), ("e", 10.1)]
    assert X.steady(split) == split, "a price that stays there is a price"


def test_the_cash_flows_listed_add_up_to_what_the_rate_is_worked_from():
    x = built()
    b = x["xirr"]["india"]
    assert b["moves"][0] == {"day": "2026-06-01", "what": "Worth", "name": "what you hold", "amount": 2500, "currency": "INR"}
    assert [(m["day"], m["what"], m["amount"]) for m in b["moves"][1:]] == [(DAYS[4], "Dividend", 200.0), (DAYS[3], "Bought", -1100), (DAYS[0], "Bought", -1000)]
    assert x["mix"]["sector"][0]["holdings"] == ["A"] and x["mix"]["size"][0]["holdings"] == ["A"]


def words(sc):
    return [" ".join(it.lines) for it, _x, _y, _s in sc.walk() if isinstance(it, Text)]


@pytest.mark.parametrize("level,show", [("pro", "value"), ("pro", "pct"), ("free", "gain")])
def test_the_report_prints_the_pages_own_figures_whole_and_apart(level, show):
    view = {"rows": VIEW["rows"] + [{**VIEW["rows"][0], "symbol": f"S{i}", "name": f"A company with a rather long name number {i} Limited", "sector": f"Sector {i}"} for i in range(14)], "usd_inr": 90.0}
    x = {**built("nifty50,gold,metal,fd", 7.0, level, view=view), "plan": "Basic", "plan_pro": "Pro"}
    x["flags_themes"] = {"themes": {"themes": [{"theme": "Banks", "pct": 60.0, "value": 5.0, "holdings": [{"name": "A"}]}], "none": None, "note": "A note."},
                         "flags": {"holdings": [{"name": "A", "stand_out": [{"name": "Profit ahead of cash"}], "positives": [], "built_at": "2026-05-01"}], "decks": 1, "carry": 1, "note": "From the deck."},
                         "changes": {"cards": [{"name": "A", "date": "2026-05-02", "since": "", "kind": "results_day", "lines": ["Profit rose 9%."]}]}}
    line = L.against(level, view, ITEMS, {}, TRADES, DIVS, charts, now="2026-06-01", vs="nifty50,gold,metal,fd", fd=7.0)
    got = P.pages(x, line, order=["nifty50", "gold", "metal", "fd"], show=show, picked="India.")
    for sc in got:
        assert not sc.overflow and not sc.cut and not label_overlaps(sc), (sc.title, sc.overflow, sc.cut, label_overlaps(sc))
        assert all(0 <= it.box().x and it.box().bottom <= sc.h for it, _x, _y, _s in sc.walk() if isinstance(it, Text)), sc.title
    said = "\n".join(t for sc in got for t in words(sc))
    b = x["xirr"]["india"]
    assert P.pc(b["xirr"] * 100, signed=True) in said and P.cash(x["concentration"]["total"]) in said
    assert f"closes from {P.day(DAYS[2])}" in said and "Fixed deposit, 7%" in said
    assert "Profit ahead of cash" in said and "Profit rose 9%." in said and "Banks" in said
    assert ("Past falls" in said) == (level == "pro") and ("on the Pro plan" in said) == (level != "pro")
    for h in x["concentration"]["holdings"]:
        assert h["name"] in said, "every holding is in it"
    for name in ("Yahoo", "Kite", "GOLDBEES"):
        assert name not in said, "no data supplier's name"
    assert P.render(x, line, order=["nifty50"], show=show).startswith(b"%PDF")


def test_the_report_of_an_account_with_nothing_dated_says_so():
    view = {"rows": [{**VIEW["rows"][0], "symbol": "B"}], "usd_inr": None}
    x = X.build("free", view, [], {}, [], [], charts, {}, now="2026-06-01")
    line = L.against("free", view, [], {}, [], [], charts, now="2026-06-01")
    said = "\n".join(t for sc in P.pages(x, line, order=["nifty50"]) for t in words(sc))
    assert "No dated cash flows to work from yet" in said
