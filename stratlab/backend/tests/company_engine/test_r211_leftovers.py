"""R211: what the deck review left: an old promise's word, a filing kind said twice, a travel company read as a hotel owner."""
from types import SimpleNamespace as NS

from app.company_engine import family as FA
from app.company_engine.docs.sections import management as MG
from app.company_engine.docs.sections import market as MK


def _ctx(day="2026-12-22", fye=3):
    return NS(model=NS(header=NS(prices_as_of=day, built_at="", fye_month=fye)))


def _p(period, result="unchecked", said="2022-05-06"):
    return NS(period=period, result=result, said_on=said, target="10%")          # (ov r1: a promise that names a figure)


def test_a_promise_whose_results_are_out_is_not_waited_for():
    assert MG.result_words(_ctx(), _p("FY23")) == "Not checked"                   # (changed on purpose, ov r1: "No figure filed" was said of a tax rate the deck prints)
    assert MG.result_words(_ctx(), _p("Q2 FY27")) == "Not checked"            # to September 2026, reported by mid December
    assert MG.result_words(_ctx(), _p("FY27")) == "Can't check yet"
    assert MG.result_words(_ctx(), _p("")) == "No period named"                   # (changed on purpose, ov252: nothing filed later can settle it)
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


def test_a_us_companys_promises_are_in_dollars_beside_ten_years_of_tables():
    """R212 (the live UNH deck): the long tables say no unit; India's stay in crore."""
    from app.company_engine.figures import business as BU
    ys = [f"Dec {y}" for y in range(2018, 2026)]
    tables = {"pl": {"cols": ys, "rows": {"Sales": [2.0e5 + 3.5e4 * i for i in range(7)] + [447567.0], "Net Profit": [12000.0] * 8}}}
    g = {"metric": "revenue", "low": 450000.0, "high": 455000.0, "unit": "million", "period": "FY25", "what": "2025 revenue outlook of $450 billion to $455 billion",
         "quote": "including revenues of $450 billion to $455 billion", "said_at": "2025-01-16"}
    card = {"guidance": [g], "read": []}
    inputs = {"region": "US", "as_of": "2026-12-23", "report_card": card, "page_facts": {"currency": "USD", "unit": "$ million"}}
    assert BU.numbers(inputs, tables, False, 12)["unit"] == "$ million" == BU.numbers({"region": "US"}, tables, False, 12)["unit"]
    got = BU.promises(inputs, tables, False, 12)[0]
    assert got and got[0].target == "$450.0 bn to $455.0 bn" and got[0].actual == "$447.6 bn" and got[0].result == "met"
    assert BU.numbers({"region": "IN"}, tables, False, 3)["unit"] == "₹ crore"


def test_ov252_a_promise_says_the_period_it_was_for_or_that_none_was_named():
    from app.company_engine.docs.sections.base import Ctx
    from tests.company_engine.test_cdeck2b_deck import RICH
    m = RICH["cement"]()
    said = list(m.management.promises)
    none = said[0].model_copy(update={"period": "", "result": "unchecked", "actual": "", "target": "20%",
                                      "said_on": max(p.said_on for p in said)})          # (ov r1: the latest said come first)
    ctx = lambda ps: Ctx(m.model_copy(update={"management": m.management.model_copy(update={"promises": ps})}), audience="admin")      # noqa: E731
    t = next(b for b in MG.management(ctx([*said[1:], none])).blocks if b.id == "promises")
    assert [getattr(c, "label", None) or c["label"] for c in t.columns][:4] == ["What was said", "Said on", "What it named", "For"]
    rows = {r["key"]: r["cells"] for r in t.rows}
    last = next(c for c in rows.values() if c["what"]["text"].startswith(none.what[:30]))
    assert last["for"]["text"] == "No period named" == last["result"]["text"]
    assert all(c["for"]["text"].strip() not in ("", "\u2013") for c in rows.values())
    card = MG.management(ctx([none])).blocks[0].meta["items"][0]
    assert card["kind"]["text"] == "Named: 20%, no period"
