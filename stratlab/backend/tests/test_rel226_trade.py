"""Release 226, notebooks and options: the trader's review of 24 Dec 2026 (findings 6, 12, 16 and 18)."""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app import library, public, research
from app.engine.hold import worst_fall
from app.models import Strategy
from tests.test_notebooks import EMA, api  # noqa: F401  (fixture)

NOW = datetime.now(timezone.utc).date()


class Prov:
    max_days = {"1d": 3650, "1h": 730, "15m": 365, "5m": 120}
    asked: list = []

    def ready(self):
        return True

    def warmup_days(self, tf, candles=210):
        return candles * 2

    def history(self, inst, tf, days):
        Prov.asked.append(days)
        first = NOW - timedelta(days=days)
        out = []
        for i in range(days + 1):
            d = first + timedelta(days=i)
            if d.weekday() < 5:
                c = 100 + (d.toordinal() % 40)
                out.append({"t": f"{d.isoformat()}T00:00:00+05:30", "o": c, "h": c + 1, "l": c - 1, "c": c, "v": 1000})
        return out


class Registry:
    def provider(self, market):
        return Prov()

    def resolve(self, iid):
        return Prov(), {"id": iid, "symbol": "RELIANCE", "market": "IN", "type": "EQ", "step": 1, "lot": 1, "currency": "INR"}


RULES = Strategy(entry=[{"l": {"t": "price"}, "op": "xa", "r": {"t": "sma", "p": 20}}], exit=[{"l": {"t": "price"}, "op": "xb", "r": {"t": "sma", "p": 20}}])


def ask(**kw):
    return SimpleNamespace(**{"instrument": "IN:1", "days": 365, "bars": None, "upload": None, "start": None, "end": None, **kw})


# ---------- 16: a test between two dates ----------
def test_a_test_between_two_dates_reads_nothing_after_its_last_day():
    Prov.asked = []
    a, b = date(NOW.year - 3, 2, 3), date(NOW.year - 3, 9, 30)
    got = research.load(Registry(), RULES, ask(start=a, end=b))
    days = [x["t"][:10] for x in got["bars"]]
    assert days[-1] <= b.isoformat() and days[got["start"]] >= a.isoformat()
    assert days[got["start"] - 1] < a.isoformat()                       # history before the first day, for the rules' own averages
    assert got["start"] >= 200 and got["days"] == (b - a).days + 1
    assert Prov.asked[0] >= (NOW - a).days                              # one read, back to the first day
    # the last so many days, as before
    plain = research.load(Registry(), RULES, ask())
    assert plain["days"] == 365 and plain["bars"][-1]["t"][:10] >= (NOW - timedelta(days=4)).isoformat()


def test_a_notebook_runs_between_two_dates_and_its_later_checks_keep_them(api):      # noqa: F811
    nb = api.post("/notebooks", json={"name": "BTC trend", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    a, b = (NOW - timedelta(days=1200)).isoformat(), (NOW - timedelta(days=500)).isoformat()
    url = f"/notebooks/{nb['id']}/experiments"
    exp = api.post(url, json={"days": 700, "start": a, "end": b}).json()["experiment"]
    assert exp["range"]["from"][:10] == a and exp["range"]["to"][:10] == b and exp["days"] == 701
    assert exp["req_range"] == {"start": a, "end": b} and "buy_hold_mdd" in exp["stats"]
    assert api.post(url, json={"days": 700, "start": a, "end": b}).status_code == 409           # the same dates again: nothing new to run
    wf = api.post(f"{url}/1/walkforward").json()["walkforward"]
    assert all(w["test_to"] <= b for w in wf["windows"])
    bad = api.post(url, json={"days": 700, "start": b, "end": a})
    assert bad.status_code == 400 and "The end date is before the start date." in bad.text
    # the last 700 days is another test, and an older run keeps no dates
    plain = api.post(url, json={"days": 700}).json()["experiment"]
    assert "req_range" not in plain and plain["range"]["to"][:10] > b


def test_dates_that_cannot_be_tested_say_why():
    for kw, code, words in (({"start": date(2024, 5, 1), "end": date(2024, 1, 1)}, "dates_order", "The end date is before the start date."),
                            ({"start": date(1999, 1, 1), "end": date(2000, 1, 1)}, "dates_early", "Prices for these candles go back to ")):
        with pytest.raises(research.ResearchError) as e:
            research.load(Registry(), RULES, ask(**kw))
        assert e.value.code == code and e.value.message.startswith(words)


def test_a_run_between_two_dates_is_its_own_set_up():
    now = f"{NOW.isoformat()}T10:00:00+00:00"
    run = {"v": 3, "created_at": now, "strategy": RULES.model_dump(), "instrument": {"id": "IN:1"}, "days": 214, "req_days": 214,
           "req_range": {"start": "2020-02-01", "end": "2020-09-01"}, "range": {"from": "2020-02-03", "to": "2020-09-01"}}
    same = {"start": "2020-02-01", "end": "2020-09-01"}
    assert research.unchanged([run], RULES, "IN:1", 214, now, same) == 3
    assert research.unchanged([run], RULES, "IN:1", 214, now) is None                 # the last 214 days are another test
    assert research.unchanged([run], RULES, "IN:1", 214, now, {**same, "end": "2020-08-01"}) is None
    before = {**run, "days": 1825, "req_range": None}
    assert research.describe_change(before, run) == "5 years → 1 Feb 2020 to 1 Sep 2020"
    assert research.range_dates(run) == {"start": date(2020, 2, 1), "end": date(2020, 9, 1)} and research.range_dates(before) == {}


# ---------- 18: buying and holding's own worst fall ----------
def test_buy_and_holds_worst_fall_is_kept_beside_the_strategys():
    assert worst_fall([100, 120, 90, 150, 135]) == pytest.approx(-25.0)
    assert worst_fall([100, 101, 102]) == 0 and worst_fall([]) == 0
    got = research.load(Registry(), RULES, ask())
    st = research.run(RULES, got)["stats"]
    assert -40 < st["buy_hold_mdd"] < 0
    # an older run keeps none: the library reads it off the run's own line
    old = {"stats": {}, "series": {"buy_hold": [500000, 600000, None, 450000]}}
    assert library._hold_fall(old) == pytest.approx(-25.0)
    assert library._hold_fall({"stats": {}, "series": {}}) is None


# ---------- 12: a shared run keeps the name it ran under ----------
def test_a_name_the_notebook_was_given_follows_each_run_and_a_typed_one_does_not():
    exp = {"v": 1, "strategy": {"name": "RSI 14 under 30 · RELIANCE"}, "stats": {}, "verdict": {}}
    nb = {"name": "RSI 14 under 35 · NIFTY 50 stocks", "strategy": {"name": "RSI 14 under 35 · NIFTY 50 stocks"}}
    assert research.run_name(nb, exp) == "RSI 14 under 30 · RELIANCE"
    assert public.snapshot(nb, exp)["name"] == "RSI 14 under 30 · RELIANCE"
    assert research.run_name({**nb, "name": nb["name"] + " 2"}, exp) == "RSI 14 under 30 · RELIANCE"
    assert research.run_name({**nb, "name": "My dip test"}, exp) == "My dip test"
    assert research.run_name({"name": "Untitled notebook", "strategy": {"name": "Untitled notebook"}}, exp) == "Untitled notebook"


# ---------- 6: the options backtest says what it leaves out ----------
def test_an_options_result_says_the_builders_times_are_not_used():
    from app.options.backtest import builder_note
    from tests.test_options_backtest import req
    s = req().strategy
    s.timing.entry, s.timing.squareoff = "09:30", "15:15"
    assert builder_note(s).startswith("The builder's times (09:30 to 15:15 IST) aren't used: each trade enters at a day's close and is held until its expiry")
    assert "Not used either" not in builder_note(s)
    s.risk.dailyLoss, s.risk.legStopPct = 5000, 50
    assert builder_note(s).endswith("Not used either: the sold-leg stop, the daily loss cap.")
