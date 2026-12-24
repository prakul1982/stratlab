"""rel217 (the owner, 24 Dec, on the Paper guide: "Chemic als", "electrici ty" in six cards across a page): no word is drawn in two pieces."""
import pytest

from app.theme_engine.gates.layout import check  # noqa: F401  (the gate reads layout/checks)
from app.theme_engine.layout import checks as CK
from app.theme_engine.layout import measure as ms
from app.theme_engine.layout.scene import Scene
from app.theme_engine.narrative.text import theme_in_sentence
from app.theme_engine.viz.illustrate import icon_cards

COSTS = [("Wood and fibre", "The largest cost, covering wood, pulp or waste paper."), ("Fuel and power", "Drying paper needs steam and electricity, from "
         "coal, biomass or the grid."), ("Chemicals", "Pulping, bleaching and coating need caustic soda, dyes and other chemicals."),
         ("Staff costs", "Wages for plant, sales and office employees."), ("Freight", "Moving bulky reels and boxes by road and rail adds cost."),
         ("Interest and depreciation", "Large machines are funded by loans and wear out over time.")]


@pytest.mark.parametrize("n", range(1, 7))
@pytest.mark.parametrize("w,h", [(12.1, 1.6), (12.1, 4.5), (6.0, 4.5), (4.0, 6.0)])
def test_the_cards_keep_every_word_whole_whatever_their_number_and_room(n, w, h):
    sc = icon_cards([{"icon": "coins", "title": t, "text": x} for t, x in COSTS[:n]], w=w, h=h, cols=n)
    assert not sc.cut, sc.cut


def test_six_cards_stand_three_across():
    assert icon_cards([{"icon": "coins", "title": t, "text": x} for t, x in COSTS], w=12.1, h=4.5, cols=6).meta["cols"] == 3


def test_a_word_wider_than_its_place_is_set_smaller_and_one_still_cut_is_a_finding():
    sc = Scene(10, 2, id="x")
    t = sc.text(0, 0, ms.width("electricity", 12) + 0.02, "electricity", 16)
    assert t.lines == ["electricity"] and t.size <= 12 and not sc.cut
    sc.text(0, 1, 0.4, "electricity", 11)
    assert sc.cut and [f.code for f in CK.check_scene(sc) if "two pieces" in f.message] == ["L3"]
    assert not ms.cut_words("https://www.example.com/a/very/long/address/of/a/filing.pdf", 11, 1.0)


def test_a_themes_name_in_a_sentence_keeps_no_stray_capital():
    assert theme_in_sentence("Paper and Paperboard") == "paper and paperboard"
    assert theme_in_sentence("IT services") == "IT services" and theme_in_sentence("Indian pharma") == "Indian pharma"
    assert theme_in_sentence("Nuclear and SMRs") == "nuclear and SMRs"


def test_a_money_axis_says_its_unit_whatever_the_smallest_amount_prints_as():
    # Coca-Cola's account read "0 20,000 40,000 60,000" beside "$47.9 bn": its depreciation of $1,050 m prints as "$1.1 bn"
    from app.theme_engine.viz.base import USD_M, money_unit
    assert money_unit([{"value": 47941.0, "display": "$47.9 bn"}, {"value": 1050.0, "display": "$1.1 bn"}]) == USD_M
    assert money_unit([{"value": 1950.0, "display": "$1.1 bn"}]) == ""


def test_a_tables_text_column_is_never_narrower_than_its_longest_amount():
    # Indus Towers' measures: "−₹3,436 cr" stood on two lines beside a long "What it is" column
    from app.theme_engine.layout.table import TableSpec, text_widths
    rows = [["Net debt", "−₹3,436 cr", "Quarter to Sep 2026", "Borrowings less cash and liquid investments at the period's end, as the company states it in its own results " * 2]] * 3
    t = TableSpec(["Measure", "Latest", "Period", "What it is"], rows, [False] * 4, 0, None, 11)
    for w in (9.0, 7.0, 6.0):
        got = text_widths(t, [0, 1, 2, 3], w)
        assert got[1] > ms.width("−₹3,436 cr", 11) and abs(sum(got) - w) < 1e-6
