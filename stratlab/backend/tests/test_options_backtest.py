"""feat109: options backtests on the exchanges' end-of-day F&O files (app/options/eod.py, app/options/backtest.py,
app/options_bt_routes.py). Real files are trimmed slices of the exchange's own (tests/fixtures/options_eod: NSE's old file
for June 2023, its common file across the weekly expiry's move from Thursday to Tuesday in Aug-Sep 2025, BSE's for SENSEX);
whole runs use the made-up market of tests/fake_options_eod.py. Nothing here reads the network."""
import math
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from app.engine import costs as C
from app.models import OptBacktestReq
from app.options import backtest as B
from app.options import eod
from app.options import greeks as G
from tests import fake_options_eod as F

FIX = Path(__file__).parent / "fixtures" / "options_eod"


@pytest.fixture
def fake_db(monkeypatch):
    from app import db
    from tests.fake_db import FakeSupabase
    f = FakeSupabase()
    monkeypatch.setattr(db, "_client", f)
    eod.forget()
    yield f
    eod.forget()


def fixture_text(ex: str, name: str, day: str) -> str:
    return (FIX / f"{ex}_{name}_{day}.csv").read_text()


class FixtureFiles:
    """The archive as eod.Source reads it, answering from the committed slices."""

    def __init__(self):
        self.asked = []

    def text(self, url: str):
        import re
        self.asked.append(url)
        m = re.search(r"BhavCopy_NSE_FO_0_0_0_(\d{4})(\d{2})(\d{2})_F_0000", url)
        if m:
            d = f"{m[1]}-{m[2]}-{m[3]}"
        else:
            m = re.search(r"/fo(\d{2})([A-Z]{3})(\d{4})bhav", url)
            if not m:
                return None
            d = date(int(m[3]), eod.MONTHS.index(m[2]) + 1, int(m[1])).isoformat()
        p = FIX / f"nse_nifty_{d}.csv"
        return p.read_text() if p.exists() else None


def req(**kw) -> OptBacktestReq:
    s = {"underlying": "NIFTY", "exchange": "NFO", "expiry": "current",
         "legs": [{"side": "sell", "opt": "CE", "offset": 0}, {"side": "sell", "opt": "PE", "offset": 0}],
         "risk": {"stopType": "none", "tgtType": "none"}, **kw.pop("strategy", {})}
    return OptBacktestReq(**{"strategy": s, "entry": kw.pop("entry", {"mode": "dte", "dte": 2}), "start": kw.pop("start", "2023-01-02"),
                             "end": kw.pop("end", "2026-10-27"), **kw})


def kept_days(days: list[str]) -> list[B.Day]:
    """Fixture days read the way a fetch keeps them (the file, trimmed, packed and unpacked)."""
    import json
    out = []
    for d in days:
        _, ch = eod.read_file(fixture_text("nse", "nifty", d), ["NIFTY"])
        kept = eod.unpack_day(json.loads(json.dumps(eod.pack_day(eod.trim(d, ch["NIFTY"], "NIFTY")))))
        out.append(B.Day(d, kept, "NIFTY", "NFO"))
    return out


_FAKE: dict[str, tuple] = {}


def fake_days(a: date, b: date) -> list[B.Day]:
    """The made-up market's trading days, read as a fetch keeps them (each day's chains read once for the module)."""
    out, d = [], a
    while d <= b:
        if F.trading(d):
            if d.isoformat() not in _FAKE:
                _, ch = eod.read_file(F.day_csv(d), ["NIFTY"])
                _FAKE[d.isoformat()] = eod.trim(d.isoformat(), ch["NIFTY"], "NIFTY")
            out.append(B.Day(d.isoformat(), _FAKE[d.isoformat()], "NIFTY", "NFO"))
        d += timedelta(days=1)
    return out


def flat_day(day="2026-01-05", expiry="2026-01-08", spot=24000.0, vol=0.15, step=50, n=20, lot=75, settle=None) -> B.Day:
    """A made-up day of one expiry priced at one volatility (Black's formula, no smile), every contract traded."""
    t = G.years_to(expiry, eod.close_time(day))
    f = spot * math.exp(G.RATE * t) if t > 0 else spot
    rows = {}
    for i in range(-n, n + 1):
        k = spot + i * step
        rows[float(k)] = {o: [round(G.black76(f, k, t, vol, o, G.RATE), 2) if t > 0 else max(0.0, (spot - k) if o == "CE" else (k - spot)),
                              None, 1000, 10] for o in ("CE", "PE")}
    return B.Day(day, {expiry: {"lot": lot, "lot_from": "file", "spot": spot, "fut": None, "settle_under": settle, "rows": rows}},
                 "NIFTY", "NFO")


# ---------- reading the files ----------
def test_old_file_lot_read_off_open_interest_and_expiry_day_settlement():
    day, ch = eod.read_file(fixture_text("nse", "nifty", "2023-06-15"), ["NIFTY"])
    assert day == "2023-06-15"
    e = ch["NIFTY"]["2023-06-15"]
    assert (e["lot"], e["lot_from"]) == (50, "oi")          # NIFTY's lot was 50 in June 2023; the old file doesn't state it
    # on its expiry day the expiring options' settlement column is the underlying's final settlement price
    first = next(line for line in fixture_text("nse", "nifty", "2023-06-15").splitlines() if ",15-Jun-2023," in line and "OPTIDX" in line)
    assert e["settle_under"] == float(first.split(",")[9])
    assert ch["NIFTY"]["2023-06-22"]["settle_under"] is None
    assert e["spot"] is None and ch["NIFTY"]["2023-06-29"]["fut"]     # the old file has no underlying close; the futures' is there


def test_common_file_states_lot_and_underlying_and_bse_sensex():
    day, ch = eod.read_file(fixture_text("nse", "nifty", "2025-09-02"), ["NIFTY"])
    e = ch["NIFTY"]["2025-09-02"]
    assert day == "2025-09-02" and (e["lot"], e["lot_from"]) == (75, "file") and e["spot"] == 24579.6
    assert e["settle_under"] == 24579.6                     # the first Tuesday expiry, settled at the underlying's settlement
    day, ch = eod.read_file(fixture_text("bse", "sensex", "2026-11-27"), ["SENSEX"])
    assert day == "2026-11-27" and sorted(ch["SENSEX"])[0] == "2026-12-03"
    assert ch["SENSEX"]["2026-12-03"]["lot"] == 20
    with pytest.raises(ValueError):
        eod.read_file("a,b,c\n1,2,3\n", ["NIFTY"])


def test_addresses_and_first_days():
    assert eod.urls_for("NIFTY", date(2023, 6, 15)) == [
        "https://nsearchives.nseindia.com/content/historical/DERIVATIVES/2023/JUN/fo15JUN2023bhav.csv.zip",
        "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_20230615_F_0000.csv.zip"]
    assert eod.urls_for("NIFTY", date(2025, 9, 2))[0].endswith("/content/fo/BhavCopy_NSE_FO_0_0_0_20250902_F_0000.csv.zip")
    assert eod.urls_for("SENSEX", date(2023, 6, 15)) == []          # BSE has no such file before 2024
    assert eod.urls_for("SENSEX", date(2024, 7, 15)) == ["https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_20240715_F_0000.CSV"]
    assert eod.first_day("SENSEX") == date(2024, 1, 1) and eod.first_day("FINNIFTY") == date(2021, 1, 11)
    assert eod.first_day("RELIANCE") == eod.FIRST_DAY


def test_trim_keeps_near_expiries_and_strikes_within_the_band():
    _, ch = eod.read_file(F.day_csv(date(2026, 10, 1)), ["NIFTY"])
    kept = eod.trim("2026-10-01", ch["NIFTY"], "NIFTY")
    lvl = F.level(date(2026, 10, 1))
    assert all((date.fromisoformat(e) - date(2026, 10, 1)).days <= eod.MAX_EXPIRY_DAYS for e in kept)
    assert all(abs(k / lvl - 1) <= eod.BAND["index"] for e in kept.values() for k in e["rows"])
    raw = eod.pack_day(kept)
    assert eod.unpack_day(raw) == {e: {**x, "rows": {k: {o: list(v) for o, v in s.items()} for k, s in x["rows"].items()}}
                                   for e, x in kept.items()}


# ---------- the model: IV backed out of a close, and delta ----------
def test_iv_inversion_and_delta():
    f, k, t = 24000.0, 24500.0, 30 / 365
    for vol in (0.08, 0.15, 0.4):
        for opt in ("CE", "PE"):
            px = G.black76(f, k, t, vol, opt, G.RATE)
            assert G.implied_vol(px, f, k, t, opt, G.RATE) == pytest.approx(vol, abs=1e-6)
    assert G.implied_vol(0.01, f, 20000.0, t, "CE", G.RATE) is None       # below intrinsic: no volatility gives it
    day = flat_day(vol=0.15)
    m = day.model("2026-01-08")
    assert m["forward_from"] == "parity" and m["atm_iv"] == pytest.approx(0.15, abs=0.002)
    fn = day.option_fn("2026-01-08")
    q = day.quotes("2026-01-08")
    c = day.contracts("2026-01-08")
    g = fn(q[c.key("CE", 24200.0)], 24200.0, "CE", m)
    exact = G.greeks(m["forward"], 24200.0, m["t"], 0.15, "CE")
    assert g["iv_from"] == "price" and g["delta"] == pytest.approx(exact["delta"], abs=0.01)
    assert fn(q[c.key("PE", 23800.0)], 23800.0, "PE", m)["delta"] < 0


# ---------- strike selection ----------
def _run(day_list, legs, **kw):
    r = req(strategy={"legs": legs, **kw.pop("strategy", {})}, **kw)
    return B.Run(day_list, r.strategy, r.entry, r.exit.hold, r.slip)


def test_strikes_by_distance_premium_and_delta():
    day = flat_day()
    atm = day.atm("2026-01-08")
    assert atm == 24000.0
    legs, _ = _run([day], [{"side": "sell", "opt": "CE", "offset": 2}, {"side": "sell", "opt": "PE", "offset": 2},
                           {"side": "buy", "opt": "CE", "offset": -1}])._legs(day, "2026-01-08")
    assert [lg["strike"] for lg in legs] == [24100.0, 23900.0, 23950.0]
    legs, _ = _run([day], [{"side": "sell", "opt": "CE", "offset": 150}], strategy={"offsetUnit": "points"})._legs(day, "2026-01-08")
    assert legs[0]["strike"] == 24150.0
    q = day.quotes("2026-01-08")
    c = day.contracts("2026-01-08")
    prem = {k: q[c.key("PE", k)]["ltp"] for k in c.strikes if c.key("PE", k) in q}
    want = min(prem, key=lambda k: abs(prem[k] - 40))
    legs, _ = _run([day], [{"side": "sell", "opt": "PE", "pick": "premium", "premium": 40}])._legs(day, "2026-01-08")
    assert legs[0]["strike"] == want and "premium" in legs[0]["why"]
    legs, _ = _run([day], [{"side": "sell", "opt": "CE", "pick": "delta", "delta": 0.2}])._legs(day, "2026-01-08")
    m = day.model("2026-01-08")
    deltas = {k: G.option(q[c.key("CE", k)], k, "CE", m)["delta"] for k in c.strikes[15:]}
    assert legs[0]["strike"] == min(deltas, key=lambda k: abs(deltas[k] - 0.2)) and "model delta" in legs[0]["why"]
    # lots: each leg's lots times the structure's, times the expiry's lot as the file states it
    legs, _ = _run([day], [{"side": "sell", "opt": "CE", "offset": 0, "lots": 2}], strategy={"sizing": {"lots": 3}})._legs(day, "2026-01-08")
    assert legs[0]["qty"] == 2 * 3 * 75


# ---------- charges, worked by hand ----------
def test_round_trip_charges_match_a_worked_example():
    """Sell 1 lot (75) of a call at ₹100 and buy it back at ₹50, ₹20 a order, no slippage. By hand, at the builder's rates:
    open: STT 0.15% of ₹7,500 = 11.25; exchange 0.03513% = 2.63475; SEBI 0.0001% = 0.0075; GST 18% of (20 + 2.63475 + 0.0075)
    = 4.075605; close: exchange 1.317375; SEBI 0.00375; stamp 0.003% of ₹3,750 = 0.1125; GST 18% of (20 + 1.321125) =
    3.8378025. Brokerage 2 × 20. Total 63.2392825."""
    d1 = flat_day("2026-01-05", "2026-01-08")
    d2 = flat_day("2026-01-06", "2026-01-08")
    for d, px in ((d1, 100.0), (d2, 50.0)):
        d.exps["2026-01-08"]["rows"][24000.0]["CE"][0] = px
        d.exps["2026-01-08"]["rows"][24000.0]["PE"][0] = px            # the forward stays at 24,000
    d3 = flat_day("2026-01-07", "2026-01-08")
    r = req(strategy={"legs": [{"side": "sell", "opt": "CE", "offset": 0}], "risk": {"stopType": "none", "tgtType": "credit_pct", "tgt": 40}},
            entry={"mode": "weekday", "weekday": 0}, slip=0)
    out = B.Run([d1, d2, d3], r.strategy, r.entry, 0, 0).go()
    t = out["trades"][0]
    assert (t["entry_t"], t["exit_t"]) == ("2026-01-05", "2026-01-06") and t["why"].startswith("Target")
    assert t["gross"] == pytest.approx(3750.0)
    ci = t["cost_items"]
    assert ci["brokerage"] == 40 and ci["stt"] == pytest.approx(11.25, abs=0.005) and ci["exchange"] == pytest.approx(3.95, abs=0.005)
    assert ci["sebi"] == pytest.approx(0.01, abs=0.005) and ci["stamp"] == pytest.approx(0.11, abs=0.005)
    assert ci["gst"] == pytest.approx(7.91, abs=0.005) and ci["stt_exercise"] == 0
    assert t["costs"] == pytest.approx(63.24, abs=0.005)
    assert out["equity"][-1] == pytest.approx(r.strategy.sizing.capital + 3750 - 63.2392825, abs=0.01)


def test_held_to_expiry_settles_and_charges_stt_on_exercise():
    """Buy a 24,000 call and sell a 24,200 call; held to expiry with the final settlement at 24,100: the bought call is
    exercised (intrinsic ₹100, STT 0.15% × 100 × 75 = 11.25), the sold one expires worthless; no orders on settlement."""
    d1 = flat_day("2026-01-06", "2026-01-08")
    d2 = flat_day("2026-01-07", "2026-01-08")
    d3 = flat_day("2026-01-08", "2026-01-08", spot=24100.0, settle=24100.0)
    r = req(strategy={"legs": [{"side": "buy", "opt": "CE", "offset": 0}, {"side": "sell", "opt": "CE", "offset": 4}]},
            entry={"mode": "dte", "dte": 2}, slip=0)
    out = B.Run([d1, d2, d3], r.strategy, r.entry, 0, 0).go()
    t = out["trades"][0]
    assert t["exit_t"] == "2026-01-08" and t["settle"] == 24100.0 and t["why"].startswith("Held to expiry")
    assert t["move"] == round((24100.0 / t["forward"] - 1) * 100, 2)      # how far the underlying went while it was held (web249: the page draws it)
    assert [lg["exit"] for lg in t["legs"]] == [100.0, 0.0]
    assert t["cost_items"]["stt_exercise"] == pytest.approx(C.IN_OPTIONS_EXERCISE * 100 * 75) == pytest.approx(11.25)
    assert t["cost_items"]["brokerage"] == 40                     # the two opening orders only


def test_slippage_worsens_each_fill():
    day = flat_day()
    r = _run([day], [{"side": "sell", "opt": "CE", "offset": 0}, {"side": "buy", "opt": "PE", "offset": 0}], slip=2)
    legs, _ = r._legs(day, "2026-01-08")
    assert legs[0]["entry"] < legs[0]["close_in"] < legs[0]["close_in"] * 1.03
    assert legs[1]["entry"] > legs[1]["close_in"]
    assert legs[0]["entry"] == pytest.approx(round(legs[0]["close_in"] * 0.98 / 0.05) * 0.05, abs=0.001)


# ---------- expiries: weekly, monthly, holidays, the exchange's calendar ----------
def test_weekly_expiry_moves_from_thursday_to_tuesday():
    """Aug-Sep 2025: NIFTY's weekly expiry was Thursday 28 Aug, then Tuesday 2 Sep; 27 Aug was a holiday. One trading day
    before each: 26 Aug (not the holiday) and 1 Sep."""
    days = kept_days(["2025-08-25", "2025-08-26", "2025-08-28", "2025-08-29", "2025-09-01", "2025-09-02", "2025-09-03"])
    assert B.expiries_of(days) == ["2025-08-28", "2025-09-02", "2025-09-09", "2025-09-30"]
    assert B.monthly_expiries(B.expiries_of(days)) == {"2025-08-28", "2025-09-30"}
    r = req(entry={"mode": "dte", "dte": 1}, slip=0)
    run = B.Run(days, r.strategy, r.entry, 0, 0)
    assert run.entries() == {"2025-08-26": "2025-08-28", "2025-09-01": "2025-09-02"}
    out = run.go()
    assert [(t["entry_t"], t["exit_t"], t["expiry"]) for t in out["trades"]] == [
        ("2025-08-26", "2025-08-28", "2025-08-28"), ("2025-09-01", "2025-09-02", "2025-09-02")]
    assert out["trades"][1]["settle"] == 24579.6
    assert all(t["lot"] == 75 for t in out["trades"])
    # on a weekday that is a holiday, the trading day before it in that week
    assert B.entry_days([d.day for d in days], "weekday", weekday=2) == {"2025-08-26": None, "2025-09-03": None}
    # the month's expiry picked on 25 Aug is 28 Aug; on 29 Aug, 30 Sep
    assert B.pick_expiry(days[0], "month") == "2025-08-28"
    assert B.pick_expiry(days[3], "month") == "2025-09-30"
    assert B.pick_expiry(days[2], "current") == "2025-09-02"        # never the expiry of the entry day itself
    assert B.pick_expiry(days[2], "next") == "2025-09-09"


def test_old_file_holiday_moved_the_monthly_expiry(fake_db):
    """June 2023: the monthly NIFTY expiry was listed for Thursday 29 Jun until that day became a holiday; from then the
    file lists it under Wednesday 28 Jun. A position opened on the 29 Jun expiry follows it and settles on 28 Jun.
    Read through the on-demand fetch, from the old file's addresses."""
    files = FixtureFiles()
    f = eod.Fetcher(lambda: eod.Source(files, None, pace=0))
    days = ["2023-06-12", "2023-06-13", "2023-06-14", "2023-06-15", "2023-06-16", "2023-06-26", "2023-06-27", "2023-06-28", "2023-06-30"]
    st = f.start("NIFTY", days, wait=True)
    assert st["done"] == len(days) and not st["error"]
    assert files.asked[0].endswith("/content/historical/DERIVATIVES/2023/JUN/fo12JUN2023bhav.csv.zip")
    assert eod.missing("NIFTY", days) == []
    assert f.start("NIFTY", days, wait=True)["total"] == 0                  # kept: nothing read again
    eod.forget()
    loaded = B.load("NIFTY", "2023-06-12", "2023-06-30", days)
    assert [d.day for d in loaded] == days
    assert "2023-06-29" not in B.expiries_of(loaded) and "2023-06-28" in B.expiries_of(loaded)
    r = req(strategy={"expiry": "month"}, entry={"mode": "weekday", "weekday": 0}, start="2023-06-12", end="2023-06-30", slip=0)
    out = B.Run(loaded, r.strategy, r.entry, 0, 0).go()
    t = out["trades"][0]
    assert (t["entry_t"], t["exit_t"], t["expiry"], t["moved_from"]) == ("2023-06-12", "2023-06-28", "2023-06-28", "2023-06-29")
    settle = next(float(line.split(",")[9]) for line in fixture_text("nse", "nifty", "2023-06-28").splitlines() if ",28-Jun-2023," in line)
    assert t["settle"] == settle and t["lot"] == 50 and t["lot_from"] == "oi"
    # the weekly: one trading day before Thursday 15 Jun, settled that day
    r = req(entry={"mode": "dte", "dte": 1}, start="2023-06-12", end="2023-06-30", slip=0)
    out = B.Run(loaded, r.strategy, r.entry, 0, 0).go()
    assert (out["trades"][0]["entry_t"], out["trades"][0]["exit_t"]) == ("2023-06-14", "2023-06-15")


def test_fetch_stops_when_the_archive_turns_us_away(fake_db):
    class Nothing:
        def text(self, url):
            return None
    f = eod.Fetcher(lambda: eod.Source(Nothing(), None, pace=0))
    days = [d.isoformat() for d in (date(2026, 9, 1) + timedelta(days=i) for i in range(20)) if F.trading(d)]
    st = f.start("NIFTY", days, wait=True)
    assert st["none"] == 6 and "try again later" in st["error"]


def test_store_is_bounded(fake_db, monkeypatch):
    """Past CAP_BYTES the least recently used months are dropped (never the one being written)."""
    monkeypatch.setattr(eod, "CAP_BYTES", 30_000)
    f = eod.Fetcher(lambda: F.source(date(2026, 10, 27)))
    days = [d.isoformat() for d in (date(2026, 7, 1) + timedelta(days=i) for i in range(70)) if F.trading(d)]
    assert days[-1][:7] == "2026-09"
    f.start("NIFTY", days, wait=True)
    u = eod.usage()["underlyings"]["NIFTY"]
    assert (u["months"], u["first"], u["last"]) == (1, "2026-09", "2026-09")
    from app import db
    assert db.get_setting(eod.MONTH_KEY.format(u="NIFTY", ym="2026-07")) is None
    assert eod.missing("NIFTY", days[:5]) == days[:5]                # dropped: read again when a backtest needs them


# ---------- the four checks on options trades ----------
def test_luck_checks_on_options_trades():
    days = fake_days(date(2026, 1, 1), date(2026, 9, 30))
    r = req(entry={"mode": "dte", "dte": 2}, start="2026-01-01", end="2026-09-30")
    res = B.run_backtest(r, days)
    v = res["verdict"]
    assert [c["id"] for c in v["checks"]] == ["unseen", "nearby", "shuffle", "sample"]
    n = res["stats"]["n"]
    assert n >= 30
    by = {c["id"]: c for c in v["checks"]}
    assert by["sample"]["data"]["trades"] == n and by["sample"]["status"] == "pass"
    u = by["unseen"]["data"]
    assert u["built_trades"] + u["unseen_trades"] == n and u["split_index"] == res["series"]["split"]
    nb = by["nearby"]["data"]
    assert nb["rows"] == [4, 3, 2, 1] and nb["cols"] == [-2, -1, 0, 1, 2] and len(nb["grid"]) == 4 and all(len(r) == 5 for r in nb["grid"])
    assert nb["grid"][nb["yours"][0]][nb["yours"][1]] == pytest.approx(res["stats"]["ret"], abs=0.01)
    assert by["shuffle"]["data"]["runs"] == 1000 and by["shuffle"]["data"]["yours"] == pytest.approx(res["stats"]["mdd"], abs=0.01)
    assert v["verdict"] in ("edge", "mixed", "luck", "no_edge")
    assert all(s["action"] != "paper_trade" for s in v["suggestions"])
    assert B.EOD_NOTE in res["notes"]
    # the account adds up: the start, every trade's P&L after charges
    assert res["series"]["equity"][-1] == pytest.approx(r.strategy.sizing.capital + sum(t["pnl"] for t in res["trades"]), abs=0.05)
    assert sum(c["pnl"] for c in res["cycles"]) == pytest.approx(sum(t["pnl"] for t in res["trades"]), abs=0.05)
    # a weekday entry's nearby rows are entry days from yours
    res2 = B.run_backtest(req(entry={"mode": "weekday", "weekday": 4}, start="2026-01-01", end="2026-09-30"), days)
    assert next(c for c in res2["verdict"]["checks"] if c["id"] == "nearby")["data"]["rows"] == [-2, -1, 0, 1, 2]


def test_too_few_trades_is_said():
    days = fake_days(date(2026, 8, 3), date(2026, 8, 31))
    res = B.run_backtest(req(entry={"mode": "dte", "dte": 2}, start="2026-08-03", end="2026-08-31"), days)
    by = {c["id"]: c for c in res["verdict"]["checks"]}
    assert res["verdict"]["verdict"] == "not_enough"
    assert by["shuffle"]["status"] == "skip" and by["sample"]["status"] == "fail"


def test_stop_target_and_days_held_on_the_combined_premium():
    days = fake_days(date(2026, 3, 2), date(2026, 6, 30))
    res = B.run_backtest(req(entry={"mode": "dte", "dte": 4}, exit={"hold": 1}, start="2026-03-02", end="2026-06-30"), days, checks=False)
    assert res["trades"] and all(t["held"] == 1 and t["why"] == "Held 1 trading day" for t in res["trades"] if t["exit_t"])
    res = B.run_backtest(req(strategy={"risk": {"stopType": "credit_pct", "stop": 1, "tgtType": "none"}}, entry={"mode": "dte", "dte": 4},
                             start="2026-03-02", end="2026-06-30"), days, checks=False)
    assert any(t["why"].startswith("Stop") for t in res["trades"])


def test_india_vix_band_skips_entries():
    days = fake_days(date(2026, 3, 2), date(2026, 4, 30))
    vix = {d.day: (12.0 if i % 2 else 25.0) for i, d in enumerate(days)}
    r = req(strategy={"vix": {"min": 0, "max": 15}}, entry={"mode": "weekday", "weekday": 1}, start="2026-03-02", end="2026-04-30")
    res = B.run_backtest(r, days, vix=vix, checks=False)
    assert res["skips"].get("India VIX outside the band", 0) >= 1
    assert all(vix[t["entry_t"]] <= 15 for t in res["trades"])


def test_signal_entries_from_notebook_rules():
    bars = [{"t": f"{d.day}T00:00:00", "o": 100 + i, "h": 101 + i, "l": 99 + i, "c": 100 + i + (3 if i % 10 == 5 else 0), "v": 1}
            for i, d in enumerate(fake_days(date(2026, 3, 2), date(2026, 5, 29)))]
    from app.models import Strategy
    rules = Strategy(**{"tf": "1d", "entry": [{"l": {"t": "price"}, "op": "gt", "r": {"t": "sma", "p": 3}}],
                        "exit": [{"l": {"t": "price"}, "op": "lt", "r": {"t": "sma", "p": 3}}]})
    sig = B.signal_days(bars, rules, "2026-03-16")
    assert sig and all(a >= "2026-03-16" for a, _ in sig)


# ---------- the routes ----------
@pytest.fixture
def w(monkeypatch):
    from tests import world
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def _wait(eod_mod, seconds=60):
    end = time.time() + seconds
    while eod_mod.FETCHER.status().get("running") and time.time() < end:
        time.sleep(0.05)


BODY = {"strategy": {"underlying": "NIFTY", "exchange": "NFO", "expiry": "current",
                     "legs": [{"side": "sell", "opt": "CE", "offset": 1}, {"side": "sell", "opt": "PE", "offset": 1}],
                     "risk": {"stopType": "none", "tgtType": "none"}},
        "entry": {"mode": "dte", "dte": 2}, "start": "2026-08-03", "end": "2026-10-27", "slip": 0.5}


def test_pro_runs_a_backtest_after_its_days_are_read(w):
    c, h = w["client"], w["headers"]
    r = c.post("/options/backtest", json=BODY, headers=h("pro-token"))
    assert r.status_code == 200 and r.json()["status"] == "fetching"
    assert r.json()["fetch"]["total"] > 50 and r.json()["fetch"]["eta_s"] > 0
    _wait(eod)
    st = {"fetch": eod.FETCHER.status(), "kept": eod.usage()}   # (changed on purpose, clean209: its /status route went, no page asked)
    assert st["fetch"]["done"] == st["fetch"]["total"] and st["kept"]["underlyings"]["NIFTY"]["days"] > 50
    r = c.post("/options/backtest", json=BODY, headers=h("pro-token"))
    got = r.json()
    assert r.status_code == 200 and got["status"] == "done", got
    res = got["result"]
    assert res["eod"] == "End-of-day prices: entries and exits fill at the day's close. Not intraday."
    assert res["verdict"]["headline"] and len(res["verdict"]["checks"]) == 4 and res["trades"] and res["cycles"]
    assert res["range"]["to"] <= "2026-10-27"


def test_free_and_basic_are_locked_and_see_the_sample(w):
    c, h = w["client"], w["headers"]
    for tok in ("free-token", "basic-token"):
        r = c.post("/options/backtest", json=BODY, headers=h(tok))
        assert r.status_code == 402 and r.json()["detail"]["plan"] == "pro"
        assert "Options backtests are on the Pro plan" in r.json()["detail"]["message"]
    s = c.get("/options/backtest/sample")
    assert s.status_code == 200 and s.json()["result"]["verdict"]["checks"]


def test_requests_outside_the_data_are_refused(w):
    c, h = w["client"], w["headers"]
    bad = {**BODY, "strategy": {**BODY["strategy"], "underlying": "SENSEX", "exchange": "BFO"}, "start": "2023-06-01"}
    r = c.post("/options/backtest", json=bad, headers=h("pro-token"))
    assert r.status_code == 422 and "2024" in r.text
    long = {**BODY, "start": "2021-01-04"}
    assert c.post("/options/backtest", json=long, headers=h("pro-token")).status_code == 422
    mcx = {**BODY, "strategy": {**BODY["strategy"], "exchange": "MCX"}}
    assert c.post("/options/backtest", json=mcx, headers=h("pro-token")).status_code == 422


def test_the_notes_say_which_lot_each_trade_was_sized_on():
    """31 Dec 2026: "how charges and lots are taken" promised the lots, and the notes said only the charges."""
    t = lambda d, n: {"entry_t": d, "lot": n}      # noqa: E731
    assert B.lots_note([t("2026-01-20", 75), t("2025-12-02", 75)], "NIFTY") == \
        "Each trade uses its own contract's lot from the exchange's file: 75 NIFTY in every trade."
    assert B.lots_note([t("2026-01-02", 65), t("2025-12-02", 75), t("2026-02-02", 65)], "NIFTY") == \
        "Each trade uses its own contract's lot from the exchange's file: 75 NIFTY, then 65 from the trade of 2 Jan 2026."
    assert B.lots_note([], "NIFTY") is None and B.lots_note([{"entry_t": "2024-01-02", "lot": 0}], "NIFTY") is None
