"""Round 44 (Release 262): the two P0s of the live log of 31 Dec 2026, each of which left a section out of a US theme's page."""
from types import SimpleNamespace as NS

import pytest

from app.theme_engine.contracts import Block, FigureValue
from app.theme_engine.docs import fmt, refs
from app.theme_engine.docs import spec as S
from app.theme_engine.lens import library as LIB
from app.theme_engine.narrative import text as T


@pytest.mark.parametrize("region,want", [("US", "$340.0 bn"), ("IN", "₹3.40 lakh cr")])
def test_a_companys_own_measure_is_in_the_money_of_its_market(region, want):
    """US aerospace: "has the highest Order book, ₹3.40 lakh cr": dollars printed in the lens file's rupees, beside a median in dollars."""
    fv = FigureValue(key="orders_held", value=340000.0, unit="amt")
    co = NS(company=NS(name="A"), figures=NS(ops=NS(kpis={"orders_held": fv}), figures={}))
    model = NS(companies={"A": co}, aggregates={}, series={}, header=NS(region=region, unit="$ million" if region == "US" else "₹ crore"))
    assert refs.display(model, "co:A:kpi:capital_goods:orders_held") == want


@pytest.mark.parametrize("fam", sorted(LIB.load()))
def test_no_lens_measure_of_a_us_theme_prints_in_rupees(fam):
    for k in LIB.load()[fam].kpis:
        u = LIB.local_kpi(k, "US").unit
        assert "₹" not in u and "₹" not in fmt.show(12.0, fmt.kind_of(k.id, "", u), "ok", u), (fam, k.id)


def test_a_credit_with_the_address_of_its_name_is_read_as_one_sentence():
    """US semiconductors: "The line on [Axcelis] is from Wikipedia, CC BY-SA." was read in pieces, for its link, and "The line on" ends on a joining word."""
    spans = [{"text": "The line on "}, {"text": "Axcelis Technologies", "name": True, "url": "https://en.wikipedia.org/wiki/Axcelis"}, {"text": " is from Wikipedia, CC BY-SA."}]
    b = S.words("credit:x", spans)
    assert isinstance(b, Block)
    got = [t for _, t in S._span_texts(b.rows, "x")]
    assert got == ["The line on  is from Wikipedia, CC BY-SA."] and not any(T.placeholder(t) for t in got)
    cut = S.words("credit:x", spans[:2])                       # a line that is cut is still one
    assert any(T.placeholder(t) for _, t in S._span_texts(cut.rows, "x"))
