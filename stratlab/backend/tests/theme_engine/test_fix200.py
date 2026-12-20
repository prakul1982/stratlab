"""fix200: the guide's titles keep the capitals of the primer's names, and the explainer-ordered guide leaves the money map out."""
from __future__ import annotations

import json

from app.theme_engine.docs import guide
from app.theme_engine.narrative.text import in_sentence, join_and
from tests.theme_engine import guide201_fixtures as G
from tests.theme_engine import r2b_fixtures as F


def test_a_list_in_a_sentence_keeps_its_names_capitals_and_lowers_a_plain_phrase():
    # the live Cement guide read "ordinary Portland Cement, portland Pozzolana Cement, portland Slag Cement and white cement"
    assert join_and(in_sentence(["Ordinary Portland Cement", "Portland Pozzolana Cement", "Portland Slag Cement", "White cement"])) == \
        "Ordinary Portland Cement, Portland Pozzolana Cement, Portland Slag Cement and white cement"
    assert in_sentence(["Home builders", "Government projects", "OPC (ordinary Portland)", "Pan-India makers"]) == \
        ["home builders", "government projects", "OPC (ordinary Portland)", "Pan-India makers"]
    # an acronym says nothing of the case; a word written with a capital elsewhere in the list is a name
    assert in_sentence(["Split AC", "Commercial HVAC", "Portland cement", "Ordinary Portland Cement"]) == \
        ["split AC", "commercial HVAC", "Portland cement", "Ordinary Portland Cement"]


def _cement(types):
    m, about = F.golden("cement")
    p = dict(G.primer("cement"))
    p["types"] = [{"name": t, "icon": "bag", "line": "A kind of cement for some uses."} for t in types]
    return guide.build(m, p, about)


def test_the_types_title_keeps_portland_cement_capitalised():
    g = _cement(["Ordinary Portland Cement", "Portland Pozzolana Cement", "Portland Slag Cement", "White cement"])
    head = next(s for s in g.sections if s.id == "types").headline
    assert head == "Its main types: Ordinary Portland Cement, Portland Pozzolana Cement, Portland Slag Cement and white cement", head


def test_the_explainer_guide_leaves_the_money_map_out_and_says_so():
    m, about = F.golden("air-conditioners")
    p = G.primer("air-conditioners")
    assert p.get("money_flow")                                   # the AC capture keeps the earlier primer's money flow
    g = guide.build(m, p, about)
    assert "money_flow" not in {s.id for s in g.sections}
    assert "Also, from" not in json.dumps([s.model_dump() if hasattr(s, "model_dump") else str(s) for s in g.sections])
    assert any(o["kind"] == "money_flow" and "explainer" in o["why"] for o in (g.omitted or []))
    # a primer with no explainer still draws who pays whom
    plain = guide.build(m, {"money_flow": p["money_flow"], "rules": p.get("rules")}, about)
    assert "money_flow" in {s.id for s in plain.sections}
