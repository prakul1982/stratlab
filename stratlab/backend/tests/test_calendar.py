from datetime import date, datetime, timedelta, timezone

from app import daily_report
from app.data import calendar
from app.kite_service import IST, token_valid
from app.options import recorder


def india_ends(monkeypatch, year: int = 2026):
    """The installed package with India's holidays to the end of `year` and no further, whichever version is installed: 4.13.5, out on 31 Dec
    2026, has 2027 and 4.13.4 has not. The other markets keep what the package has."""
    import exchange_calendars as xc
    real, india = calendar._calendar, xc.get_calendar("XBOM", end=f"{year}-12-31")
    monkeypatch.setattr(calendar, "_calendar", lambda code: india if code == "XBOM" else real(code))
    calendar._holiday_cache.clear()


def test_every_market_says_where_its_holidays_come_from_and_how_far_ahead(monkeypatch):
    monkeypatch.setattr(calendar, "CIRCULARS", {})      # hol207: without a circular beside the list, as this test means it
    india_ends(monkeypatch)
    from app import platform_check
    calendar._extra.clear()
    monkeypatch.setattr(calendar, "extra_holidays", lambda m: set())
    monkeypatch.setattr(calendar, "auto_status", lambda m="IN": {})
    rows = {r["market"]: r for r in calendar.all_coverage(date(2026, 10, 4))}
    assert list(rows) == ["IN", "MCX", "CDS", "US", "UK", "EU", "JP", "CMDTY", "CRYPTO", "FX"]
    assert rows["IN"]["source"] == "Exchange's own list, read daily" and rows["CDS"]["source"] == rows["IN"]["source"]
    assert rows["US"]["source"] == "Built-in calendar rules"
    for m in ("CRYPTO", "FX"):
        assert rows[m]["state"] == "none" and rows[m]["next"] is None
    assert rows["CRYPTO"]["source"] == "No exchange holidays: trades 24/7"                  # DJ-024: each its own
    assert rows["FX"]["source"] == "No exchange holidays: trades on weekdays"
    us = rows["US"]
    assert us["state"] == "ok" and us["days_left"] >= 60 and us["next"] == "2026-11-26" and us["next_name"] == "Thanksgiving"
    assert rows["JP"]["next_name"] == "Health and Sports Day"           # the "(2022 onwards)" note is dropped
    assert rows["IN"]["known_until"] == calendar.known_until("IN").isoformat()
    # close to the end of what's known: a warning, with what to do about it
    late = calendar.coverage("US", calendar.known_until("US") - timedelta(days=30))
    assert late["state"] == "warn" and late["days_left"] == 30 and "exchange_calendars" in late["hint"]
    ind = calendar.coverage("IN", calendar.known_until("IN") - timedelta(days=10))
    assert ind["state"] == "warn" and "paste" in ind["hint"]
    # the platform check: one row, a warning naming the markets that run short (from 20 Dec, when next year's list is due: owner,
    # 4 Nov, the check moved from 20 days before the end of the year to 8, keeping its intent)
    near = calendar.known_until("IN") - timedelta(days=8)
    res = platform_check.check_calendar(near)
    assert res["state"] == "warn" and "India (NSE/BSE) (8 days)" in res["detail"] and "Crypto" not in res["detail"]
    # ...before then a list to the end of the year is all the exchange has published: a pass that says so
    early = platform_check.check_calendar(calendar.known_until("IN") - timedelta(days=20))
    assert early["state"] == "pass" and calendar.AWAITED in early["detail"]
    assert platform_check.check_calendar(calendar.known_until("IN") - timedelta(days=200))["state"] == "pass"


def test_the_exchanges_list_extends_indias_coverage(monkeypatch):
    calendar._extra.clear()
    monkeypatch.setattr(calendar, "extra_holidays", lambda m: {"2027-03-22"})
    monkeypatch.setattr(calendar, "auto_status", lambda m="IN": {"days": ["2027-03-22", "2027-01-26"]} if m == "IN" else {})
    assert calendar.covered_until("IN") == date(2027, 12, 31) and calendar.covered_until("MCX") == date(2027, 12, 31)
    assert calendar.covered_until("US") == calendar.known_until("US")       # the exchange's list is India's only
    row = calendar.coverage("IN", date(2027, 3, 1))
    assert row["next"] == "2027-03-22" and row["state"] == "ok"
    assert calendar.coverage("IN", date(2027, 1, 20))["next_name"] == "Republic Day"
    calendar._holiday_cache.clear()
    calendar._extra.clear()


def test_exchange_holidays_weekends_and_always_open_markets():
    assert not calendar.is_trading_day("IN", date(2025, 10, 2))          # Gandhi Jayanti
    assert calendar.is_holiday("IN", date(2025, 10, 2))
    assert calendar.is_trading_day("IN", date(2025, 10, 3))
    assert not calendar.is_trading_day("US", date(2025, 12, 25))          # Christmas
    assert not calendar.is_trading_day("UK", date(2025, 12, 26))          # Boxing Day
    assert not calendar.is_trading_day("IN", date(2025, 9, 27))           # a Saturday
    assert not calendar.is_holiday("IN", date(2025, 9, 27))               # weekends aren't "holidays"
    assert calendar.is_trading_day("CRYPTO", date(2025, 9, 27))
    assert calendar.is_trading_day("FX", date(2025, 12, 25)) and not calendar.is_trading_day("FX", date(2025, 9, 27))
    assert "2025-10-02" in calendar.holidays("IN", date(2025, 9, 25), 30)
    assert calendar.is_trading_day("IN", date(2031, 6, 3))                # past the published calendar: weekdays count


def test_report_and_recorder_skip_holidays():
    holiday = datetime(2025, 10, 2, 10, 15, tzinfo=timezone.utc)             # 15:45 India time, report window
    assert daily_report.due("IN", holiday) is None
    assert daily_report.due("IN", datetime(2025, 10, 3, 10, 15, tzinfo=timezone.utc)) == "2025-10-03"
    assert daily_report.due("CRYPTO", datetime(2025, 10, 2, 23, 57, tzinfo=timezone.utc)) == "2025-10-02"
    assert not recorder.in_hours(datetime(2025, 10, 2, 6, 0, tzinfo=timezone.utc))      # 11:30 IST on the holiday
    assert recorder.in_hours(datetime(2025, 10, 3, 6, 0, tzinfo=timezone.utc))


def test_kite_token_lasts_until_the_6am_reset():
    at = lambda d, h, m=0: datetime(2025, 10, d, h, m, tzinfo=IST)
    assert token_valid("2025-10-03", at(3, 9))
    assert token_valid("2025-10-03", at(4, 0, 30))                           # just after midnight: still fine
    assert token_valid("2025-10-03", at(4, 5, 59))
    assert not token_valid("2025-10-03", at(4, 6, 0))                        # Zerodha's reset
    assert not token_valid("2025-10-02", at(4, 1))
    assert not token_valid(None, at(4, 1))


def test_next_login_says_when_indian_data_returns(monkeypatch):
    from app import kite_auto
    from app.config import settings
    for k in ("KITE_USER_ID", "KITE_PASSWORD", "KITE_TOTP_SECRET"):
        monkeypatch.setattr(settings, k, "x")
    monkeypatch.setattr(settings, "KITE_AUTO_LOGIN_AT", "08:10")
    al = kite_auto.AutoLogin(kite=None, on_login=lambda: None)
    assert al.next_login(datetime(2025, 10, 4, 6, 30, tzinfo=IST)) == datetime(2025, 10, 4, 8, 10, tzinfo=IST)
    assert al.next_login(datetime(2025, 10, 4, 9, 0, tzinfo=IST)) is None          # past it: if still offline, it failed
    monkeypatch.setattr(settings, "KITE_TOTP_SECRET", "")
    assert al.next_login(datetime(2025, 10, 4, 6, 30, tzinfo=IST)) is None          # no auto-login set up


def test_a_database_error_is_not_kept_as_no_holidays(monkeypatch):
    monkeypatch.setattr(calendar, "CIRCULARS", {})      # hol207: without a circular beside the list, as this test means it
    import time
    from app import db
    calendar._extra.clear()
    monkeypatch.setattr(db, "get_setting", lambda k: (_ for _ in ()).throw(RuntimeError("down")))
    assert calendar.extra_holidays("IN") == set()
    assert time.time() - calendar._extra["IN"][0] > 500        # asked again within about 30 s, not ten minutes
    monkeypatch.setattr(db, "get_setting", lambda k: '["2027-03-22"]' if k == calendar.SETTING + "IN" else None)
    calendar._extra["IN"] = (time.time() - 40 - 570, set())
    assert calendar.extra_holidays("IN") == {"2027-03-22"}
    calendar._extra.clear()


def test_a_fresh_exchange_list_replaces_the_days_inside_its_span(monkeypatch):
    import json
    from app import db
    store = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    store[calendar.AUTO + "IN"] = json.dumps({"days": ["2025-11-05", "2026-03-04", "2026-08-15", "2026-10-02"], "at": "x"})
    state = calendar.refresh_from_exchange(lambda: ["2026-01-26", "2026-03-03", "2026-10-02", "2026-12-25"], "IN")
    # 4 Mar and 15 Aug fall inside the span of the new list (26 Jan to 25 Dec) and are not in it: dropped (moved or withdrawn);
    # 5 Nov 2025 is before the span: kept
    assert state["days"] == ["2025-11-05", "2026-01-26", "2026-03-03", "2026-10-02", "2026-12-25"]
    assert json.loads(store[calendar.AUTO + "IN"])["days"] == state["days"]
    later = calendar.refresh_from_exchange(lambda: ["2027-01-26", "2027-03-22"], "IN")      # next year's list: this year's days stay
    assert later["days"] == state["days"] + ["2027-01-26", "2027-03-22"]


def test_an_empty_or_failed_exchange_list_keeps_the_last_good_one(monkeypatch):
    import json
    from app import db
    store = {calendar.AUTO + "IN": json.dumps({"days": ["2026-10-02"], "at": "x"})}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    for fetch in (lambda: [], lambda: (_ for _ in ()).throw(RuntimeError("busy"))):
        state = calendar.refresh_from_exchange(fetch, "IN")
        assert state["days"] == ["2026-10-02"] and state["error"]


def test_the_exchange_names_its_holidays_r84_014(monkeypatch):
    import json
    import httpx
    from app import db
    from app.intel.filings import NSEFilings
    body = {"CM": [{"tradingDate": "10-Nov-2026", "description": "Diwali-Balipratipada"},
                   {"tradingDate": "25-Dec-2026", "description": "Christmas"}]}
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=body) if r.url.path.startswith("/api") else httpx.Response(200, text="<html></html>"))
    got = NSEFilings(transport=t).holidays(named=True)
    assert got == [("2026-11-10", "Diwali-Balipratipada"), ("2026-12-25", "Christmas")]
    store = {}
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    state = calendar.refresh_from_exchange(lambda: got, "IN")
    assert state["days"] == ["2026-11-10", "2026-12-25"] and state["names"]["2026-11-10"] == "Diwali-Balipratipada"
    assert calendar.holiday_name("IN", date(2026, 11, 10)) == "Diwali-Balipratipada"
    assert calendar.holiday_name("MCX", date(2026, 11, 10)) == "Diwali-Balipratipada"
    # a later list of plain dates keeps the names of the days outside its span, and drops none it has
    later = calendar.refresh_from_exchange(lambda: ["2027-01-26"], "IN")
    assert later["names"] == {"2026-11-10": "Diwali-Balipratipada", "2026-12-25": "Christmas"}
    assert json.loads(store[calendar.AUTO + "IN"])["names"] == later["names"]


def test_markets_send_the_holidays_just_behind_today_too(monkeypatch):
    """A "last close <day>" label names the last day the exchange traded, which is behind today: /markets sends the holidays of the
    ten days before today with the coming ones (Market Watch said "last close Sun", the day the prices were read; owner, 9 Nov)."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from app import data
    from app.data.markets import BY_ID
    asked = {}
    real = calendar.holidays

    def spy(market, start, days=60):
        asked[market] = (start, days)
        return real(market, start, days)
    monkeypatch.setattr(calendar, "holidays", spy)
    import app.main as main
    rows = {m["id"]: m for m in main.markets.markets()}
    for market in ("IN", "US"):
        start, days = asked[market]
        today = datetime.now(ZoneInfo(BY_ID[market]["tz"])).date()
        assert (today - start).days == data.HOLIDAYS_BACK == 10 and days == 70
        assert rows[market]["holidays"] == real(market, today - timedelta(days=10), 70)
    # a Tuesday morning after a Monday holiday: the Monday is in the list, so the last trading day is the Friday before
    assert "2025-10-02" in real("IN", date(2025, 10, 7) - timedelta(days=10), 70)


def _kept(monkeypatch, auto):
    import json
    from app import db
    calendar._extra.clear()
    monkeypatch.setattr(db, "get_setting", lambda k: json.dumps(auto[k]) if k in auto else None)


def test_the_exchanges_list_wins_over_the_packages_own_copy_of_the_year(monkeypatch):
    """31 Dec 2026: the package's new version has India's 2027. A holiday the exchange moves opens on its old day and shuts on its new one, in
    every segment that follows the list; a year the list doesn't hold is still the package's, and so are the years before."""
    class Package:                                   # shut on 17 May 2027, and on 1 May 2028; every other weekday is a session
        from pandas import Timestamp as _T
        first_session, last_session = _T("2006-01-02"), _T("2028-12-29")

        def is_session(self, day):
            return day not in ("2025-10-02", "2027-05-17", "2028-05-01")
    monkeypatch.setattr(calendar, "_calendar", lambda code: Package())
    monkeypatch.setattr(calendar, "CIRCULARS", {})
    calendar._holiday_cache.clear()
    _kept(monkeypatch, {calendar.AUTO + "IN": {"days": ["2025-12-25", "2027-01-26", "2027-05-18"]}})
    for m in ("IN", "MCX", "CDS"):
        assert calendar.is_trading_day(m, date(2027, 5, 17)) and not calendar.is_trading_day(m, date(2027, 5, 18)), m
        assert not calendar.is_trading_day(m, date(2028, 5, 1)) and not calendar.is_trading_day(m, date(2025, 10, 2)), m
    assert not calendar.is_trading_day("US", date(2027, 5, 17))              # another market's calendar is its own
    _kept(monkeypatch, {})                                                   # no list read: the package's year stands
    assert not calendar.is_trading_day("IN", date(2027, 5, 17)) and calendar.is_trading_day("IN", date(2027, 5, 18))
    calendar._extra.clear()
    calendar._holiday_cache.clear()


def test_the_circulars_2027_holidays_stand_until_the_exchanges_list_has_the_year(monkeypatch):
    """hol207: NSE's circulars of 22 Dec 2026 gave 2027's holidays while its list, the one read daily, still ended in Dec 2026."""
    _kept(monkeypatch, {calendar.AUTO + "IN": {"days": ["2026-12-25"]}, calendar.AUTO + "CDS": {"days": ["2026-12-25"]}})
    shut = ["2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-14", "2027-04-15", "2027-04-19", "2027-05-17", "2027-06-16", "2027-10-29"]
    for m in ("IN", "MCX"):
        assert [d for d in shut if calendar.is_trading_day(m, date.fromisoformat(d))] == []
        assert calendar.is_trading_day(m, date(2027, 4, 1)) and calendar.is_trading_day(m, date(2027, 3, 11))
    for d in (*shut, "2027-02-19", "2027-04-01", "2027-04-07", "2027-05-20"):       # the currency segment's own four
        assert not calendar.is_trading_day("CDS", date.fromisoformat(d)), d
    assert all(date.fromisoformat(d).weekday() < 5 for days in calendar.CIRCULARS.values() for d in days)
    assert calendar.holiday_name("IN", date(2027, 3, 22)) == "Holi" and calendar.holiday_name("CDS", date(2027, 4, 1)) == "Annual Bank Closing"
    assert calendar.holiday_name("CDS", date(2027, 5, 17)) == "Bakri Id"
    for m in ("IN", "MCX", "CDS"):
        row = calendar.coverage(m, date(2026, 12, 23))
        assert row["known_until"] == "2027-12-31" and row["state"] == "ok", m
    calendar._extra.clear()


def test_the_exchanges_own_list_wins_over_the_circular(monkeypatch):
    """A holiday the exchange moves after its circular is moved: a year its list holds is the list's alone."""
    _kept(monkeypatch, {calendar.AUTO + "IN": {"days": ["2027-01-26", "2027-05-18"], "names": {"2027-05-18": "Bakri Id"}}})
    assert not calendar.is_trading_day("IN", date(2027, 5, 18)) and calendar.is_trading_day("IN", date(2027, 5, 17))
    assert calendar.holiday_name("IN", date(2027, 5, 18)) == "Bakri Id"
    calendar._extra.clear()
