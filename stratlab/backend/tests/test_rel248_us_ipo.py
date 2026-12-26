"""The US IPO list no longer stands still when the calendar leaves our server's requests unanswered (Release 248): it stood at 17 December
until 26 December. A month the calendar didn't give is read from a second list, on the same rows."""
from datetime import date

from app import ipo
from app.intel.net import SourceError
from app.intel.us_calendar import second_ipo_rows

TODAY = date(2026, 12, 26)
LISTED = [{"date": "2026-12-22", "exchange": "NASDAQ Global", "name": "Acme Robotics Inc.", "numberOfShares": 10_000_000, "price": "16.00-18.00", "status": "expected", "symbol": "ACMR", "totalSharesValue": 207_000_000},
          {"date": "2026-12-18", "exchange": "NYSE", "name": "Beta Foods Corp", "numberOfShares": 5_000_000, "price": "20.00", "status": "priced", "symbol": "BTFD", "totalSharesValue": 100_000_000},
          {"date": "2026-12-15", "name": "Gone Ltd", "status": "withdrawn", "symbol": "", "price": None, "numberOfShares": None, "totalSharesValue": None},
          {"date": "", "name": "", "status": "filed"}, {"name": "Odd", "status": "rumoured"}]


class Down:
    def ipos(self, month):
        raise SourceError("The US market calendar", "no answer")


class Up:
    def ipos(self, month):
        return []


def test_the_second_list_is_read_in_the_calendars_shape():
    rows = second_ipo_rows(LISTED)
    assert [r["stage"] for r in rows] == ["upcoming", "priced", "withdrawn"]
    a, b, w = rows
    assert (a["symbol"], a["low"], a["high"], a["expected"], a["priced"]) == ("ACMR", 16.0, 18.0, "2026-12-22", None)
    assert (b["priced"], b["expected"], b["high"], b["shares"]) == ("2026-12-18", None, 20.0, 5_000_000)
    assert w["withdrawn"] == "2026-12-15" and w["low"] is None and w["shares"] is None


def test_a_month_that_didnt_answer_comes_from_the_second_list_and_isnt_a_problem():
    asked, problems = [], []
    rows, failed = ipo.read_calendar(Down(), TODAY, problems, sleep=lambda s: None,
                                     second=lambda a, b: asked.append((a, b)) or (second_ipo_rows(LISTED) if a.month == 12 else []))
    assert failed == [] and problems == [] and len(rows) == 3
    assert (date(2026, 12, 1), date(2026, 12, 31)) in asked and (date(2027, 1, 1), date(2027, 1, 31)) in asked


def test_the_second_list_is_left_alone_while_the_calendar_answers_and_said_when_both_fail():
    asked = []
    assert ipo.read_calendar(Up(), TODAY, [], sleep=lambda s: None, second=lambda a, b: asked.append(a))[1] == [] and asked == []
    problems = []

    def none(a, b):
        raise SourceError("The second list", "no answer")
    assert len(ipo.read_calendar(Down(), TODAY, problems, sleep=lambda s: None, second=none)[1]) == 4
    assert len(problems) == 8


def test_a_second_list_with_nothing_in_any_month_is_no_answer():
    problems = []
    assert len(ipo.read_calendar(Down(), TODAY, problems, sleep=lambda s: None, second=lambda a, b: [])[1]) == 4 and len(problems) == 4


def test_a_company_keeps_one_row_and_its_address_whichever_list_names_it():
    cal = [{"id": "1234-5", "stage": "upcoming", "symbol": "ACMR", "name": "Acme Robotics, Inc.", "exchange": "NASDAQ", "low": 15.0, "high": 17.0,
            "shares": 9_000_000, "amount": 153_000_000, "expected": "2026-12-20", "priced": None, "filed": None, "withdrawn": None}]
    first = ipo.merge_us([], cal, TODAY)
    then = ipo.merge_us(first, second_ipo_rows(LISTED), TODAY)
    acme = [r for r in then if r["symbol"] == "ACMR"]
    assert len(acme) == 1 and acme[0]["id"] == first[0]["id"] and acme[0]["expected"] == "2026-12-22"
    # and back: the calendar answers again, for a company first met on the second list
    beta = {**cal[0], "id": "9-9", "stage": "priced", "symbol": "BTFD", "name": "Beta Foods Corp.", "expected": None, "priced": "2026-12-18"}
    again = [r for r in ipo.merge_us(then, [beta], TODAY) if r["symbol"] == "BTFD"]
    assert len(again) == 1 and again[0]["id"] == next(r["id"] for r in then if r["symbol"] == "BTFD") and again[0]["priced"] == "2026-12-18"
