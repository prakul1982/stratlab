"""ov r1, round 10: the engine's decks read as pictures (Suzlon Energy, Palantir, ...); a rule each."""
from types import SimpleNamespace as NS

import pytest


@pytest.mark.parametrize("pbt,tax,net,says", [(2422.0, -31.0, 3163.0, True), (100.0, 25.0, 75.0, False), (100.0, -1.0, 101.0, False)])
def test_a_net_profit_above_the_one_before_tax_says_the_tax_was_a_credit(monkeypatch, pbt, tax, net, says):
    from app.company_engine.docs.sections import opening as O
    v = {"st:pbt@Mar 2026": pbt, "rs:effective_tax@Mar 2026": tax, "st:profit@Mar 2026": net}
    monkeypatch.setattr(O, "usable", lambda c, r: r in v)
    monkeypatch.setattr(O, "raw", lambda c, r: v[r])
    monkeypatch.setattr(O, "cell", lambda c, r: {"text": str(v[r]), "ref": r})
    text = "".join(s["text"] for s in O._after_tax(NS(Y="Mar 2026")))
    assert text.startswith("Tax was a credit in the year") if says else text == ""


NOT_ITS_OWN = [
    ("Apollo is a cloud-agnostic, single control layer that coordinates ongoing delivery of new features.", "Palantir Technologies Inc.", "PLTR"),
    ("TPV is the total dollar amount of payments processed through the Marqeta platform.", "Marqeta, Inc.", "MQ"),
    ("With every tap, swipe, or payment, a lot happens behind the scenes.", "Marqeta, Inc.", "MQ"),
    ("Capital One Financial also has agreements with a number of financial institutions.", "Capital One Financial Corp", "COF"),
    ("In February 2023, the Company entered into a material definitive agreement with Feishang Group.", "China Natural Resources Inc", "CHNR"),
    ("Since October 2024, he is the managing partner of LB Equity Advisors, Inc.", "Resonate Blends, Inc.", "KOAN")]
ITS_OWN = [
    ("GF is a leading global semiconductor manufacturer with operations spanning three continents.", "Globalfoundries Inc.", "GFS"),
    ("AITX is a vertically integrated developer and operator of security solutions.", "Artificial Intelligence Technology Solutions Inc.", "AITX"),
    ("Headquartered in Jacksonville, Florida, the Company operates through several subsidiaries.", "Duos Technologies Group, Inc.", "DUOT"),
    ("Lam Research is a global supplier of wafer fabrication equipment.", "Lam Research Corp", "LRCX"),
    ("Designs and sells optical parts for data centres.", "POET Technologies Inc.", "POET")]


@pytest.mark.parametrize("line,name,sym,other", [(*x, True) for x in NOT_ITS_OWN] + [(*x, False) for x in ITS_OWN])
def test_what_it_does_opens_on_the_company(line, name, sym, other):
    from app.theme_engine.narrative.blurbs import of_another_subject
    assert of_another_subject(line, name, sym) is other


@pytest.mark.parametrize("line,name,want", [
    ("UltraTech Cement, is the world's largest cement company outside China.", "UltraTech Cement Ltd", "UltraTech Cement is the world's largest cement company outside China."),
    ("Market Position: UltraTech Cement, is the largest cement company.", "UltraTech Cement Ltd", "UltraTech Cement is the largest cement company."),
    ("Incorporated in 1984, makes yarn.", "Any Yarn Ltd", "Incorporated in 1984, makes yarn."),
    ("ACC, a member of the Adani Group, makes and sells cement.", "ACC Ltd", "ACC, a member of the Adani Group, makes and sells cement.")])
def test_no_comma_between_a_name_and_its_verb(line, name, want):
    from app.theme_engine.narrative.blurbs import headless
    assert headless(line, name) == want


def test_whose_subsidiary_it_is_is_no_business():
    from app.theme_engine.narrative.blurbs import not_business
    assert not_business("Kansai Nerolac Paints is subsidiary of Kansai Paints Co.", "Kansai Nerolac Paints Ltd")
    assert not not_business("Nerolac is a subsidiary of Kansai Paints and makes decorative paints.", "Nerolac Ltd")


def _line(first, years, last=2025):
    return {"points": [{"label": f"Dec {last - years + 1 + i}", "value": v} for i, v in enumerate(first)]}


def test_lines_are_ranked_by_their_growth_a_year():
    from app.theme_engine.docs.sections import depth as D
    fuels, core = _line([4.6, 12, 31, 78, 66], 5), _line([4.2, 16, 58, 43], 4)
    assert D._yearly(core) > D._yearly(fuels)
    assert "years" not in D._grew([fuels, core, fuels], core, " of the three companies")          # not all of them have five
    assert D._grew([fuels, fuels, fuels], fuels, "") == " grew fastest over four years, "          # (five yearly points are four years of growth)
    down = _line([10, 9, 8, 7, 6], 5)
    assert D._grew([down] * 3, down, "") == " shrank least over four years, "


def test_a_tables_note_goes_to_the_appendix_with_it():
    from app.theme_engine.contracts import DocSection
    from app.theme_engine.docs import spec as S
    from app.theme_engine.layout import blocks as LB
    t = S.table("t", "T", [S.col("part", "Part")], [S.row("a", {"part": S.text_cell("A")})], "How.", "Medians of each part's companies.")
    for back in (True, False):
        b = t.model_copy(update={"meta": {**t.meta, "appendix": back}})
        sec = LB.to_section(NS(id="s", title="S", headline="S.", blocks=[b]))
        assert [x.appendix for x in sec.blocks] == [back, back], [x.id for x in sec.blocks]
    assert DocSection


def test_a_promise_keeps_the_span_its_own_words_name():
    from app.company_engine.docs.sections import management as M
    p = lambda **k: NS(**{"period": "", "what": "", "quote": "", "target": "25%", "result": "unchecked", "said_on": "2026-02-13", **k})          # noqa: E731
    assert M.when_said(p(what="Data center capacity to reach about a gigawatt in three to four years, giving about 25% market share")) == "in three to four years"
    assert M.when_said(p(period="FY27")) == "for FY27"
    assert M.when_said(p(what="Capex to continue as guided")) == ""
    assert M.result_words(None, p(what="A gigawatt in the next 12 to 18 months")) == M.RESULT_WORDS["unchecked"]
    assert M.result_words(None, p(what="Capex to continue")) == M.NO_PERIOD
