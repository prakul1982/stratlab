"""Results dates are read as far ahead as companies announce them, in the same one read, and a date past next week is listed, not held back."""
from datetime import date, datetime, timedelta

from app import daily_pages, results as R

TODAY = date(2026, 12, 25)


class Feed:
    """The exchange's board-meeting list: every meeting between the two dates asked for."""
    asked: list = []
    MEETINGS = [("AAA", "28-Dec-2026"), ("HDFCX", "16-Jan-2027"), ("LATE", "12-Feb-2027")]

    def board_meetings(self, frm: datetime, to: datetime):
        self.asked.append((frm.date(), to.date()))
        return [{"bm_symbol": s, "sm_name": s, "bm_date": d, "bm_purpose": "Financial Results", "bm_desc": "To consider the financial results"} for s, d in self.MEETINGS
                if frm <= datetime.strptime(d, "%d-%b-%Y") <= to]

    def announcements(self, *a):
        return []


def _filled(monkeypatch):
    store = {}
    monkeypatch.setattr(R.db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(R.db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(R, "without_reported", lambda rows, *a: rows)
    monkeypatch.setattr(R, "my_stocks", lambda uid, region=None: [])
    monkeypatch.setattr(R, "alerts_on", lambda uid: False)
    Feed.asked = []
    R.refresh("IN", {"in": Feed()}, set(), TODAY)


def test_a_meeting_three_weeks_and_more_ahead_is_read_in_the_same_one_read(monkeypatch):
    _filled(monkeypatch)
    assert len(Feed.asked) == 1 and Feed.asked[0][1] - TODAY >= timedelta(days=60)
    assert R.lookup("IN", "HDFCX", TODAY)["next"]["date"] == "2027-01-16"          # the company's page
    assert R.AHEAD_DAYS["US"] <= 21                                                    # a read a day there: not widened


def test_the_results_page_lists_it_under_later(monkeypatch):
    _filled(monkeypatch)
    v = R.view("IN", "u", scope="all", today=TODAY)
    assert [r["symbol"] for w in v["weeks"] for r in w["rows"]] == ["AAA"]
    assert [(r["symbol"], r["date"]) for r in v["later"]["rows"]] == [("HDFCX", "2027-01-16"), ("LATE", "2027-02-12")] and v["later"]["total"] == 2
    assert [r["symbol"] for r in R.view("IN", "u", scope="all", q="HDFCX", today=TODAY)["later"]["rows"]] == ["HDFCX"]
    assert R.view("IN", "u", scope="mine", today=TODAY)["later"]["total"] == 0


def test_the_public_calendar_lists_it_too(monkeypatch):
    _filled(monkeypatch)
    monkeypatch.setattr(daily_pages, "today", lambda: TODAY)
    body = " ".join(daily_pages.results_week().body)
    assert "Announced for later" in body and "HDFCX" in body and body.index("AAA") < body.index("Announced for later")


def test_the_calendars_weeks_ask_for_every_company_announced_for_later(monkeypatch):
    """Release 241: the Calendar draws two or four weeks, so it asks for all of them, not the page's first LATER_ROWS."""
    _filled(monkeypatch)
    few = R.view("IN", "u", scope="all", today=TODAY, later_rows=1)["later"]
    every = R.view("IN", "u", scope="all", today=TODAY, later_rows=R.MAX_ROWS)["later"]
    assert len(few["rows"]) == min(1, every["total"]) and len(every["rows"]) == every["total"] == few["total"] > 1
