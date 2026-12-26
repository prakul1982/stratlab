"""Release 250 (the live US Gold miners, 27 Dec 2026): a theme's prices are read for the companies its totals count first, the largest first."""
from app.intel import theme_routes as T

MAP = {"value_chain": [{"layer": "Producers", "companies": [{"ticker": "AA", "name": "Alcoa", "cap": 10}, {"ticker": "RGLD", "name": "Royal Gold", "cap": 22},
                                                             {"ticker": "CDE", "name": "Coeur", "cap": 12}, {"ticker": "IDR", "name": "Idaho", "cap": 0.3}]}],
       "sub_themes": [{"name": "Royalty", "companies": [{"ticker": "RGLD", "name": "Royal Gold"}]}]}
PLACED = {"AA": "Alcoa", "CDE": "Coeur", "RGLD": "Royal Gold"}


def test_the_companies_the_page_counts_come_first_and_the_largest_of_them_first():
    assert [s for s, _ in T.price_order(MAP, PLACED, "CDE,RGLD")] == ["RGLD", "CDE", "AA"]


def test_a_counted_company_outside_the_window_is_read_and_a_stranger_never_is():
    got = T.price_order(MAP, PLACED, "idr,TSLA,,CDE")
    assert got == [("CDE", "Coeur"), ("IDR", "Idaho"), ("RGLD", "Royal Gold"), ("AA", "Alcoa")]


def test_with_no_list_the_largest_come_first():
    assert [s for s, _ in T.price_order(MAP, PLACED)] == ["RGLD", "CDE", "AA"]
