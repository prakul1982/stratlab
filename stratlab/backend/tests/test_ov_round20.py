"""ov r1, round 20 (Cement, US Insurance, Enact, MBIA): what an insurer's part "earns from its customers", a count the table under it does not reach,
a peer left out with a reason that fits every peer, and a name that is letters."""
from types import SimpleNamespace as N

import pytest

from app import stock_pages as SP
from app.company_engine.docs.sections import market
from app.intel import theme_data
from app.theme_engine.contracts import FigureValue
from app.theme_engine.docs.sections import figures


@pytest.mark.parametrize("stored, name", [("Mbia Inc", "MBIA Inc"), ("Vtex", "VTEX"), ("Qgo Finance Ltd", "QGO Finance Ltd"), ("Nvni Group Ltd", "NVNI Group Ltd")])
def test_a_short_name_no_word_starts_like_is_letters(stored, name):
    assert SP.letters_up(stored) == name


@pytest.mark.parametrize("name", ["Span Divergent Ltd", "Spok Holdings, Inc", "Spel Semiconductor Ltd", "Dhan Ltd", "Xcel Energy Inc", "Ngo", "Mckay", "Jha", "Zhu", "Vlad", "Pfizer Inc"])
def test_a_word_or_a_persons_name_stays_a_word(name):
    assert SP.letters_up(name) == name


def test_a_peer_kept_out_for_its_size_says_so():
    """Enact: MGIC's 60.8% "has no operating profit stored to check it against", and neither had the nine peers in the median."""
    fv = FigureValue(key="net_margin", value=60.8, unit="%", state="check", flags=["not_reconciled", "not reconciled: " + theme_data.NO_EBITDA])
    said = market._out_why(fv)
    assert "unusual share of its revenue" in said and "no operating profit stored" in said


def test_the_flow_of_insurers_says_what_they_take_in():
    from pathlib import Path
    from app.theme_engine.docs.sections import pictures
    said = Path(pictures.__file__).read_text(encoding="utf-8")
    assert "earns from its customers" not in said and "its companies {'take in' if lender else 'sell'}, counted whole" in said


def test_the_companies_the_title_counts_and_the_table_does_not_are_named(monkeypatch):
    """Cement: "5 companies owe more than their equity" over parts that add up to four."""
    layers = [N(def_=N(id="a"), members=["A", "B", "C"]), N(def_=N(id="lends"), members=["L"])]
    monkeypatch.setattr(figures, "is_lender_layer", lambda ctx, lid: lid == "lends")
    monkeypatch.setattr(figures, "counted_layers", lambda ctx: layers)
    monkeypatch.setattr(figures, "by_cap", lambda ctx, xs: xs)
    monkeypatch.setattr(figures.S, "name_cell", lambda m, s: {"text": f"{s} Cements"})
    ctx = lambda *xs: N(model=N(layers=layers, aggregates={"theme:debt_equity_above_1:count": N(members=list(xs))}))          # noqa: E731
    assert figures._more_in_debt(ctx("A", "J")) == "One more company owes more than its equity: J Cements, in a part with no count here."
    assert figures._more_in_debt(ctx("J", "L")) == "Two more companies owe more than their equity: J Cements and L Cements, in parts with no count here."
    assert figures._more_in_debt(ctx("J", "K", "L", "M", "A")) == "Four more companies owe more than their equity, in parts with no count here."
    assert figures._more_in_debt(ctx("A", "B")) == "" and figures._more_in_debt(N(model=N(layers=layers, aggregates={}))) == ""
    # a name with a digit in it would be a figure with no source beside it, so the line goes without names
    assert figures._more_in_debt(ctx("J 2")) == "One more company owes more than its equity, in a part with no count here."
    assert figures._more_in_debt(ctx("J", "L 2")) == "Two more companies owe more than their equity, in parts with no count here."


ENTRY = dict(url="https://en.wikipedia.org/wiki/X")


@pytest.mark.parametrize("name, title, extract, another", [
    ("Dominos Pizza Inc", "Domino's Pizza Group", "Domino's Pizza Group plc is a United Kingdom-based master franchise of the pizza delivery chain Domino's.", True),
    ("Pfizer Ltd", "Pfizer", "Pfizer Inc. is an American multinational pharmaceutical and biotechnology corporation.", True),
    ("Siemens Ltd", "Siemens", "Siemens AG is a German multinational company.", True),
    ("Hitachi Energy India Ltd", "Hitachi Energy", "Hitachi Energy Ltd. is a technology company headquartered in Zurich, Switzerland.", True),
    ("Vodafone Group Public Ltd Co", "Vodafone", "Vodafone Group plc is a British multinational telecommunications company.", False),
    ("AngloGold Ashanti PLC", "AngloGold Ashanti", "AngloGold Ashanti Limited is a gold mining company, with global operations.", False),
    ("UTI Asset Management Company Limited", "UTI", "UTI Asset Management Company is an Indian asset management company.", False),
    ("Berger Paints India Ltd", "Berger Paints", "Berger Paints India Limited is an Indian multinational paint company, based in Kolkata.", False),
    ("Apple Inc.", "Apple Inc.", "Apple Inc. is an American multinational technology company that designs smartphones.", False)])
def test_an_entry_of_the_parent_or_a_namesake_is_not_the_companys(name, title, extract, another):
    from app import what_it_does as W
    e = {**ENTRY, "title": title, "extract": extract}
    assert W.another_company(e, name) is another
    if another:
        assert W.of_entry(e, name) is None


def test_a_rank_with_a_hyphen_and_one_said_as_many_are_refused():
    from app import what_it_does as W
    for said in ("Halden Oil is an American corporation and the world's second-largest oil service company.", "Halden Oil is one of India's leading manufacturer of industrial chemicals."):
        assert W.proved(said, "Halden Oil Ltd", "HALDEN", "Halden Oil") == ()
    good = "Halden Oil is one of India's leading manufacturers of industrial chemicals."
    assert W.proved(good, "Halden Oil Ltd", "HALDEN", "Halden Oil") == (good,)
