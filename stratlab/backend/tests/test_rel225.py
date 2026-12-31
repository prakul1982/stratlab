"""Release 225 (customer review round of 24 Dec 2026): figures that differed between pages."""
from datetime import date

import app.deals  # noqa: F401  (first: vix and the newsletter job import each other through it)
import app.intel.company as C
from app import deepdive, vix
from app.intel import screener


class _Hub(C.Research):
    def __init__(self, level):
        self.level = level

    def _index_level(self, region, symbol):
        return self.level


BARS = [{"t": "2026-12-23T00:00:00+05:30", "o": 25500, "h": 25600, "l": 25450, "c": 25526.4, "v": 0},
        {"t": "2026-12-24T00:00:00+05:30", "o": 25500, "h": 25510, "l": 25200, "c": 25264.0, "v": 0}]


def _last(monkeypatch, today, at):
    monkeypatch.setattr(C, "market_today", lambda region, now=None: today)
    return _Hub({"price": 25280.4, "at": at})._with_today("IN", "^NSEI", BARS, level=True)


def test_an_index_ends_on_its_close_after_midnight_at_the_weekend_and_on_a_holiday(monkeypatch):
    # 24 Dec 2026 was a Thursday, the 25th a holiday, then the weekend
    for today, at in (("2026-12-25", "2026-12-24T15:30:00+05:30"), ("2026-12-26", "2026-12-24T15:30:00+05:30"),
                      ("2026-12-25", "2026-12-25T00:06:00+05:30")):                  # a reading stamped with the shut day itself
        got = _last(monkeypatch, today, at)
        assert len(got) == 2 and got[-1]["c"] == 25280.4 and got[-1]["t"][:10] == "2026-12-24", (today, at)
    # a level of a later session is not the older candle's
    got = _last(monkeypatch, "2026-12-29", "2026-12-28T15:30:00+05:30")
    assert got[-1]["c"] == 25264.0


def test_the_vix_change_is_from_the_close_before_its_own_session(monkeypatch):
    rows = [("2026-12-22", (13.0,) * 4), ("2026-12-23", (13.07,) * 4), ("2026-12-24", (12.66,) * 4)]
    monkeypatch.setattr(vix, "daily", lambda a, b: rows)

    class Feed:
        def ready(self):
            return True

        def quotes(self, keys):
            return {keys[0]: {"ltp": 12.66, "ts": "2026-12-24T15:30:00+05:30"}}
    for today in (date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 27)):
        got = vix.feed_quote(Feed(), today)
        assert (got["prev_close"], got["change"], got["change_pct"]) == (13.07, -0.41, -3.14)


def test_a_lenders_other_income_never_makes_its_profit_a_gain():
    cols = ["Mar 2025", "Mar 2026"]
    rows = {"Revenue": [336367, 348605], "Financing Profit": [1, 2], "Other Income": [134548, 160000], "Profit before tax": [92243, 105000], "Net Profit": [73440, 83685]}
    page = {"region": "IN", "pl": {"cols": cols, "rows": rows}, "quarters": {"cols": [], "rows": {}}}
    assert screener.gain_driven_profit(page, 1) is None                        # HDFC Bank: fees and treasury income are its business
    other = {**page, "pl": {"cols": cols, "rows": {k: v for k, v in rows.items() if k != "Financing Profit"}}}
    assert "other income" in screener.gain_driven_profit(other, 1)             # any other company's still reads n/m


def test_ten_year_growth_is_worked_out_from_the_stored_years():
    cols = [f"Mar {y}" for y in range(2016, 2027)]
    sales = [38000 + i * 100 for i in range(10)] + [77255]
    n = deepdive.numbers({"region": "IN", "pl": {"cols": cols, "rows": {"Sales": sales, "Net Profit": [9328] * 10 + [20623]}}, "quarters": {}, "balance": {}, "cashflow": {}})
    assert round(n["growth"]["sales_cagr_10y"], 1) == 7.4 and round(n["growth"]["profit_cagr_10y"], 1) == 8.3
    row = C.same_rounding([{"label": "1Y", "unit": "%±", "value": -23.52, "dp": None}, {"label": "3Y", "unit": "%±", "value": -11.0, "dp": 0}])
    assert row[0].get("dp") is None and row[1]["dp"] == 0                      # the price's own year keeps its decimal


def test_a_companys_line_is_its_own_sentence_and_nothing_else():
    from app import what_it_does as W
    itc = ("Established in 1910, ITC is the largest cigarette manufacturer and seller in the country. ITC operates in four business segments at present - "
           "FMCG Cigarettes, FMCG Others, Paperboards, Paper and Packaging, and Agri Business.")
    # (changed on purpose, ov r1's one gate: a rank or a figure is never the line, and a sentence too long for it is left out, not cut)
    assert W.tidy(itc, "IN", "ITC Ltd") == ""
    own = "ITC makes cigarettes, packaged foods, paperboards and packaging. " + itc
    assert W.tidy(own, "IN", "ITC Ltd", "ITC", "ITC") == "ITC makes cigarettes, packaged foods, paperboards and packaging"
    assert W.tidy("From its own filings: 10-K; 8-K", "US", "ITC Ltd") == "" and W.tidy(None, "IN", "ITC Ltd") == "" and W.tidy("Ltd.", "IN", "ITC Ltd") == ""
    long = "The company makes " + "very useful things for many people, " * 12
    assert W.tidy(long, "IN", "ITC Ltd") == ""


def test_a_slow_slide_between_two_groups_is_not_a_change_of_class():
    # HDFC Bank: foreign holders fell every quarter while funds bought; a holder moved between classes shows in one quarter's filing
    rows = [{"label": "FIIs", "value": 39.39, "change": -8.99}, {"label": "DIIs", "value": 44.0, "change": 7.4}]
    slow = {"FIIs": [48.38, 47.67, 44.05, 41.82, 39.39], "DIIs": [36.6, 37.1, 39.9, 41.9, 44.0]}
    assert C.class_move_note(rows, slow) is None
    jump = {"FIIs": [48.38, 48.3, 48.2, 39.5, 39.39], "DIIs": [36.6, 36.7, 36.8, 44.1, 44.0]}
    assert "moved from one class to the other" in C.class_move_note(rows, jump)


def test_the_insider_net_is_of_market_trades_only():
    # AAPL, 24 Dec 2026: "Net -18,853" added share units settling, tax held back and gifts to 2,512 shares sold in the market
    rows = [{"name": "A", "change": 30104, "transactionCode": "M", "transactionDate": "2026-12-15"}, {"name": "A", "change": -30104, "transactionCode": "M", "transactionDate": "2026-12-15"},
            {"name": "A", "change": -16341, "transactionCode": "F", "transactionDate": "2026-12-15"}, {"name": "B", "change": -2398, "transactionCode": "S", "transactionDate": "2026-12-14", "filingDate": "2026-12-16", "transactionPrice": 340.1},
            {"name": "C", "change": -114, "transactionCode": "S", "transactionDate": "2026-12-11"}]
    got = C.insider_view(rows)
    assert got["net"] == -2512 and got["trades"] == 2 and got["count"] == 5
    assert got["rows"][3]["what"] == "Sold in the market" and got["rows"][3]["date"] == "2026-12-14" and got["rows"][2]["what"] == "Shares kept back for tax"
    assert C.insider_view([{"name": "A", "change": -5}])["net"] == -5          # a source with no codes: the rows' sum, as before


def test_a_strategy_up_on_the_unseen_years_is_never_said_to_have_lost_money_there():
    from app import library
    e = {"verdict": {"verdict": "luck", "checks": [{"id": "unseen", "status": "fail"}]}, "checks": [{"id": "unseen", "status": "fail"}],
         "stats": {"unseen": 10.1, "unseen_hold": 31.0, "trades": 60}}
    assert library.label(e) == "Trailed buy and hold on the unseen years"
    assert library.label({**e, "stats": {**e["stats"], "unseen": -4.0}}) == "Lost money on the unseen years"


def test_the_auction_is_read_through_its_own_days_timetable():
    from app import closing_auction as CA
    assert CA.read_hours(date(2026, 10, 5)) == ("15:14", "15:40")
    assert CA.read_hours(date(2026, 12, 8)) == ("15:29", "15:50")
    assert CA.read_hours(date(2026, 7, 1)) is None
    assert "15:00 to 15:30" in CA.settlement_for(date(2026, 12, 8)) and "15:00 to 15:30" not in CA.settlement_for(date(2026, 10, 5))


def test_the_alert_message_the_page_gives_works_as_it_is_and_a_chartink_alert_too():
    import json as J
    from app import signals as SG
    from app.signals_routes import FORMAT
    sid = "0f8fad5b-d9cb-469f-a165-70867728950e"
    got = SG.parse(J.dumps({**FORMAT, "session": sid, "time": "2026-12-24T09:30:00Z"}).encode())
    assert got["action"] == "buy" and got["qty"] == 1.0
    old = {"session": sid, "action": "buy", "qty": 1, "symbol": "<optional>", "id": "<optional alert id>", "price": "<optional: the alert's price>", "note": "<optional>"}
    assert SG.parse(J.dumps(old).encode()) == {"session": sid, "action": "buy", "qty": 1.0}          # a template pasted before today
    ck = {"stocks": "SEPOWER,ASTEC,EDUCOMP", "trigger_prices": "3.75,541.8,2.1", "triggered_at": "2:34 pm", "scan_name": "Short term breakouts",
          "scan_url": "short-term-breakouts", "alert_name": "Alert for breakouts", "webhook_url": "https://x"}
    got = SG.parse(J.dumps(ck).encode(), {"session": sid, "action": "buy", "qty": "5"})
    assert got["stocks"] == ["SEPOWER", "ASTEC", "EDUCOMP"] and got["qty"] == 5.0 and got["note"] == "Alert for breakouts"
    for query in (None, {"session": sid}):
        try:
            SG.parse(J.dumps(ck).encode(), query)
            assert False
        except SG.SignalError as e:
            assert "?session=" in e.message


def test_a_weekly_indexs_last_expiry_of_the_month_is_monthly():
    from app import positioning as P
    assert P.cycle_of("NFO", "NIFTY", "2026-12-29") == "monthly" == P.cycle_of("NFO", "BANKNIFTY", "2026-12-29")
    assert P.cycle_of("NFO", "NIFTY", "2026-12-22") == "weekly" and P.cycle_of("BFO", "SENSEX", "2026-12-31") == "monthly"
