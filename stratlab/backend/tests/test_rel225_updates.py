"""Release 225 (customer review of 24 Dec): a month's sales read from last year's column."""
from app import biz_updates as B

TMCV = """December 1, 2026
Tata Motors registered 18% growth YoY with total sales of 42,028 commercial vehicle units in
November 2026
Mumbai, 1 December 2026: Tata Motors Limited sales in the domestic & international markets for November 2026
stood at 42,028 units, compared to 35,539 units during November 2025, up 18% YoY.
Category November ’26 November ’25 Growth (Y-o-Y)
HCV Trucks 12,085 10,181 19%
Passenger Carriers 3,061 3,340 -8%
Total CV 42,028 35,539 18%
"""


def test_a_sentence_is_not_a_tables_heading():
    assert B.column_periods(TMCV, "2026-11") == ["2026-11", "2025-11"]
    assert B.own_column(42028, 35539, "Total CV 42,028 35,539 18%", TMCV, "2026-11") == (42028, 35539)
    assert B.own_column(3061, None, "Passenger Carriers 3,061 3,340 -8%", TMCV, "2026-11") == (3061, 3340)
    # a heading that names the filing's own later date with the month is no heading either
    assert B.column_periods("December 2026 November 2026\n", "2026-11") == []


def test_the_line_itself_says_which_figure_is_the_months():
    say = B.now_and_before
    assert say("in June 2026 sold 13,695 tractors registering a growth of 19.1% as against 11,498 tractors sold in June 2025.") == (13695, 11498)
    assert say("Export tractor sales in April 2026 were at 459 tractors as against 581 tractors sold in April 2025.") == (459, 581)
    assert say("increasing from 369,914 units in May 2024 to 431,275 units in May 2025") == (431275, 369914)
    assert say("Total CV 42,028 35,539 18%") == (42028, 35539)
    assert say("Passenger Carriers 3,061 3,340 -8%") == (3061, 3340)
    assert say("Total 35,539 42,028 18%") == (42028, 35539)               # the year-ago column first
    assert say("Total CV 42,028 35,539") is None                         # nothing says which: left as read
    assert say("HCV 12,085 10,181 8,200 19%") is None


def _read(at, period, value, prior, quote):
    return {"at": at, "period": period, "span": "month", "url": "u", "title": "Monthly sales", "reader": B.READER,
            "figures": [{"metric": "Total CV", "value": value, "prior": prior, "unit": "units", "basis": "month", "quote": quote, "page": 2, "headline": True}]}


def test_a_stored_read_of_last_years_column_is_put_right_without_reading_the_filing_again():
    reads = {"a": _read("2025-12-01", "2025-11", 35539, None, "Total CV 35,539 27,636 29%"),
             "b": _read("2026-12-01", "2026-11", 35539, None, "Total CV 42,028 35,539 18%")}
    m = B.series(reads)[0]
    assert m["latest"]["value"] == 42028 and m["year_ago"]["value"] == 35539 and m["change_year"] == 18.3
    # a figure read right is left alone
    good = {"b": _read("2026-12-01", "2026-11", 42028, 35539, "Total CV 42,028 35,539 18%")}
    assert B.series(good)[0]["latest"]["value"] == 42028 and B.series(good)[0]["year_ago"]["value"] == 35539
