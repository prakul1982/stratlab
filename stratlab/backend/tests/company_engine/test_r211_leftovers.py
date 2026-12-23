"""R211: what the deck review left: an old promise's word, a filing kind said twice, a travel company read as a hotel owner."""
from types import SimpleNamespace as NS

from app.company_engine import family as FA
from app.company_engine.docs.sections import management as MG
from app.company_engine.docs.sections import market as MK


def _ctx(day="2026-12-22", fye=3):
    return NS(model=NS(header=NS(prices_as_of=day, built_at="", fye_month=fye)))


def _p(period, result="unchecked", said="2022-05-06"):
    return NS(period=period, result=result, said_on=said)


def test_a_promise_whose_results_are_out_is_not_waited_for():
    assert MG.result_words(_ctx(), _p("FY23")) == "No figure filed"
    assert MG.result_words(_ctx(), _p("Q2 FY27")) == "No figure filed"            # to September 2026, reported by mid December
    assert MG.result_words(_ctx(), _p("FY27")) == "Can't check yet"
    assert MG.result_words(_ctx(), _p("")) == "Can't check yet"                   # it names no period
    assert MG.result_words(_ctx(day=None), _p("FY23")) == "Can't check yet"
    assert MG.result_words(_ctx(), _p("FY23", "met")) == "Met"
    assert MG.result_words(_ctx(day="2026-10-20", fye=12), _p("FY26")) == "Can't check yet"


def test_a_filing_kind_is_said_once():
    assert MK.card_name("Shareholder meeting: Shareholders meeting") == "Shareholder meeting"
    assert MK.card_sub("Shareholder meeting", "Shareholders meeting") == ""
    assert MK.card_sub("Shareholder meeting", "Shareholder meeting: Postal ballot") == "Postal ballot"
    assert MK.card_name("Other update: Change in Management") == "Other update: Change in Management"
    assert MK.card_name("Results") == "Results"


def test_a_travel_company_is_no_hotel_owner():
    travel = ["Consumer Services", "Leisure Services", "Tour, Travel Related Services"]
    assert FA.by_industry(travel) is None and FA.no_lens(travel)
    assert FA.by_industry(["Leisure Services", "Hotels & Resorts"]) == ("hotels", "Hotels & Resorts")
    assert not FA.no_lens(["Leisure Services"]) and not FA.no_lens([]) and not FA.no_lens(["Unheard of"])
    assert FA.problems() == []
