"""R210 (the owner's look at BHARTIARTL's deck): a table of short names and a few figures had its figures squeezed at the right edge under
headers wrapped over many lines, with the names' column mostly empty. The room the names don't need goes to the figures."""
from app.theme_engine.layout import measure as ms
from app.theme_engine.layout import table as T
from app.theme_engine.layout import tokens as tk

HEAD = ["What", "Rate the value uses, stated", "Growth the price needs", "Multiple at the end of five years"]


def test_what_the_names_do_not_need_is_shared_by_the_figures():
    t = T.TableSpec(HEAD, [["Sales", "12.0%", "11.2%", "21.4x"], ["Profit", "13.0%", "14.9%", "18.1x"]], [False, True, True, True])
    lay = T.measure_table(t, 9.0)
    names, *figures = lay.widths
    assert abs(sum(lay.widths) - 9.0) < 0.05 and max(figures) - min(figures) < 0.01
    assert names < min(figures) and all(len(ms.wrap(h, tk.SMALL, w - 2 * T.PAD_X, True)) == 1 for h, w in zip(HEAD[1:], figures, strict=True))


def test_a_table_of_figures_alone_shares_its_room_alike():
    t = T.TableSpec(HEAD[1:], [["12.0%", "11.2%", "21.4x"]], [True, True, True])
    lay = T.measure_table(t, 9.0)
    assert abs(sum(lay.widths) - 9.0) < 0.05
    assert all(len(ms.wrap(h, tk.SMALL, w - 2 * T.PAD_X, True)) == 1 for h, w in zip(HEAD[1:], lay.widths, strict=True))


def test_long_names_keep_their_width():
    name = "A related-party services agreement with the promoter group's holding company for shared offices, people and systems"
    t = T.TableSpec(["What", "FY25", "FY26"], [[name, "12.0", "14.0"]], [False, True, True])
    lay = T.measure_table(t, 6.0)
    assert lay.widths[0] > sum(lay.widths[1:])
