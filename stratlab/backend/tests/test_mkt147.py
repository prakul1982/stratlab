"""mkt147: NSE's session times from 7 Dec 2026 (closing auction 15:30-15:40, derivatives to 15:45, index contracts on their
expiry day to 15:30) and the US regular session kept for prices while Nasdaq and NYSE Arca trade overnight."""
from datetime import date, datetime, time

from app.data import markets, sessions as S

OLD, NEW = date(2026, 12, 4), date(2026, 12, 7)
NIFTY_EXPIRING = {"exchange": "NFO", "name": "NIFTY", "expiry": "2026-12-08", "instrument_type": "CE"}


def test_the_timetable_changes_on_7_december():
    assert S.continuous("cas", OLD)[1] == time(15, 15) and S.continuous("cas", NEW)[1] == time(15, 30)
    assert S.continuous("fo", OLD)[1] == time(15, 40) and S.continuous("fo", NEW)[1] == time(15, 45)
    assert S.auction("cas", NEW) == (time(15, 30), time(15, 45)) and S.close_known("cas", NEW) == time(15, 45)
    assert S.continuous("cash", NEW)[1] == time(15, 30) and S.settle_at(NEW) == time(15, 30)
    d = S.describe(NEW)
    assert d["order_entry"] == ["15:31", "15:40"] and d["expiring_index_close"] == "15:30" and d["derivatives_close"] == "15:45"


def test_index_contracts_on_their_expiry_day_stop_at_15_30():
    tue = date(2026, 12, 8)
    assert S.kind_of(NIFTY_EXPIRING, day=tue) == "fo_expiring_index" and S.continuous("fo_expiring_index", tue)[1] == time(15, 30)
    assert S.kind_of(NIFTY_EXPIRING, day=date(2026, 12, 7)) == "fo"                    # the day before: to 15:45
    stock = {"exchange": "NFO", "name": "RELIANCE", "expiry": "2026-12-29"}
    assert S.kind_of({**stock, "expiry": "2026-12-08"}, day=tue) == "fo"                # stock contracts trade to 15:45 on expiry too
    assert S.kind_of(NIFTY_EXPIRING) == "fo"                                            # no day given: as before
    assert S.continuous("fo_expiring_index", OLD)[1] == time(15, 40)                    # before 7 Dec there was no such rule


def test_auction_phases_follow_the_new_window():
    at = lambda hh, mm: datetime(2026, 12, 7, hh, mm, tzinfo=S.IST)          # noqa: E731
    assert [S.phase(at(15, 29)), S.phase(at(15, 30)), S.phase(at(15, 32)), S.phase(at(15, 41)), S.phase(at(15, 46))] == \
        ["before", "transition", "entry", "matching", "closed"]


def test_the_us_session_stays_regular_and_says_so():
    us = markets.BY_ID["US"]["hours"]
    assert (us["open"], us["close"]) == ("09:30", "16:00") and "overnight" in us["note"]


def test_encyclopedia_names_match_with_a_group_kept_and_descriptors_left_out():
    from app.intel import news
    assert news.is_about("Honeywell International", "Honeywell")                       # a descriptor left out of the title
    assert not news.is_about("Tata Steel", "Tata") and not news.is_about("Tata Consultancy Services", "Tata")
    assert not news.is_about("American International", "Honeywell")
    w = news.Wikipedia.__new__(news.Wikipedia)
    asked = []

    def lookup(name, term, cached):
        asked.append(term)
        return {"title": "American International Group"} if term == "American International Group" else None
    w._lookup = lookup
    assert w.company("American International Group")["title"] == "American International Group"
    assert asked == ["American International Group"]                                  # the name with "Group" kept, first
    asked.clear()
    w._lookup = lambda name, term, cached: asked.append(term) or None
    # (changed on purpose, sec151: the full name is tried last, "Fortis Inc." the article where "Fortis" is a page of many meanings)
    assert w.company("Ichor Holdings Ltd") is None and asked == ["Ichor Holdings", "Ichor Holdings Ltd"]     # one term when both strips agree


def test_sec151_foreign_and_partnership_names_and_items_1_and_2():
    from app.intel import news, sec
    w = news.Wikipedia.__new__(news.Wikipedia)
    asked = []
    w._lookup = lambda name, term, cached: asked.append(term) or None
    for full, first in (("Equinor ASA", "Equinor"), ("Enterprise Products Partners L.P.", "Enterprise Products Partners"),
                        ("Novo Nordisk A/S", "Novo Nordisk"), ("Fortis Inc.", "Fortis")):
        asked.clear()
        w.company(full)
        assert asked[0] == first and asked[-1] == full, (full, asked)
    assert news.is_about("Enterprise Products Partners", "Enterprise Products")
    # a 10-K headed "ITEMS 1 AND 2. BUSINESS AND PROPERTIES" has a business part (Enterprise Products)
    lines = ("ITEMS 1 AND 2. BUSINESS AND PROPERTIES\n" + "We are a leading North American provider of midstream energy services to producers and "
             "consumers of natural gas, NGLs, crude oil and petrochemicals. " * 30 + "\nITEM 1A. RISK FACTORS\nRisks.\n")
    assert sec.business_opening(lines).startswith("We are a leading North American provider of midstream energy services")
    assert sec.BUSINESS_KEY == ("business", 7)
