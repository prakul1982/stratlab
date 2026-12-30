"""deep206deck (the deck review's theme fixes): a name two companies share is printed with its symbol (D10); the guide's parts page keeps
its rows on one page where they would not fit (D2 on ten of 25 guides); a money axis says its amounts in the deck's words where they fit."""
from __future__ import annotations

from types import SimpleNamespace

from app.theme_engine.docs import spec as S
from app.theme_engine.viz import base as VB
from app.theme_engine.viz import diagram


def _model(names: dict) -> SimpleNamespace:
    return SimpleNamespace(companies={s: SimpleNamespace(company=SimpleNamespace(name=n)) for s, n in names.items()})


def test_a_name_two_companies_share_carries_the_symbol():
    m = _model({"FBP": "First Bancorp", "FNLC": "FIRST BANCORP", "JPM": "JPMorgan Chase & Co"})
    assert S.name_cell(m, "FBP")["text"] == "First Bancorp (FBP)" and S.name_cell(m, "FNLC")["text"].endswith("(FNLC)")
    assert S.name_cell(m, "JPM")["text"] == "JPMorgan Chase" and S.name_cell(m, "XYZ") == {"text": "XYZ", "name": "XYZ"}


def test_the_parts_rows_are_drawn_compact_where_they_would_not_fit():
    chips = ["Tata Consultancy Services", "Infosys", "HCL Technologies", "Wipro", "Tech Mahindra", "LTIMindtree", "Persistent Systems"]
    lanes = [{"title": f"Part {i}", "count": "12 companies counted", "chips": chips, "value": 1000.0 * (8 - i),
              "display": f"₹{8 - i},000 cr"} for i in range(5)]
    lanes.append({"title": "The smaller parts", "chips": [f"A smaller part named {i} (3 companies)" for i in range(6)]})
    sc = diagram.lanes(lanes, w=9.5, h=4.9)
    assert not sc.overflow, sc.overflow
    words = [t for t, *_ in sc.walk() if hasattr(t, "lines") and any("smaller part named 0" in ln for ln in t.lines)]
    assert words                                              # the smaller parts' names as one wrapped line of words
    full = sum(1 for it, *_ in diagram.lanes(lanes[:2], w=9.5, h=4.9).walk() if getattr(it, "role", "") == "chip")
    assert full == 2 * len(chips)                             # with room, every chip of every part, as before


def test_a_money_axis_falls_back_to_plain_numbers_where_its_words_do_not_fit():
    ticks = [0, 300000, 600000, 900000]
    assert VB.axis_text(ticks, VB.RUPEE_CR, 9.0) == ["0", "₹3 lakh cr", "₹6 lakh cr", "₹9 lakh cr"]
    # (changed on purpose, ov252: "₹3 lakh cr" takes 0.09 in more than "300,000", and the plain numbers said no unit beside panels that did)
    assert VB.axis_text(ticks, VB.RUPEE_CR, 1.5) == ["0", "₹3 lakh cr", "₹6 lakh cr", "₹9 lakh cr"]
    wide = [0, 15000, 30000, 45000]
    assert VB.axis_text(wide, VB.RUPEE_CR, 1.5) == VB.tick_text(wide, "")            # a narrow panel keeps its room where the words cost it some
    assert VB.axis_text(ticks, "%", 1.5) == VB.tick_text(ticks, "%")
