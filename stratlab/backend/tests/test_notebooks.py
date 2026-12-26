import math
import uuid
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db, main
from app.data import Registry
from app.data.coinbase import CoinbaseProvider
from app.kite_service import KiteService
from tests.test_data import PRODUCTS
from tests.fake_yahoo import fake_yahoo
from app.intel.yahoo import Yahoo
from app.models import Strategy

EMA = {"name": "Trend follower", "tf": "1d",
       "entry": [{"l": {"t": "ema", "p": 10}, "op": "xa", "r": {"t": "ema", "p": 30}}],
       "exit": [{"l": {"t": "ema", "p": 10}, "op": "xb", "r": {"t": "ema", "p": 30}}],
       "risk": {"capital": 10000, "riskPct": 2, "sl": 4, "tgt": 0, "brokerage": 0, "slippage": 0.05}}


def wavy_coinbase():
    def handler(req: httpx.Request):
        if req.url.path == "/products":
            return httpx.Response(200, json=PRODUCTS)
        if req.url.path.endswith("/ticker"):
            return httpx.Response(200, json={"price": "30000"})
        if req.url.path.endswith("/candles"):
            g = int(req.url.params["granularity"])
            s = datetime.fromisoformat(req.url.params["start"]).timestamp()
            e = datetime.fromisoformat(req.url.params["end"]).timestamp()
            out, t = [], int(s // g * g)
            while t <= e:
                d = t / 86400
                c = 30000 * (1 + 0.0004 * (d - 19000)) + 2500 * math.sin(d / 9)
                out.append([t, c * 0.99, c * 1.01, c * 0.998, c, 5.0])
                t += g
            return httpx.Response(200, json=list(reversed(out))[:300])
        return httpx.Response(404)
    return httpx.MockTransport(handler)


@pytest.fixture
def api(monkeypatch):
    rows, usage = {}, []

    def save_strategy(user_id, name, body, token, sid=None):
        sid = sid or str(uuid.uuid4())
        rows[sid] = {"id": sid, "user_id": user_id, "name": name, "body": body, "instrument_token": token,
                     "updated_at": db.now_iso()}
        return dict(rows[sid])

    def list_rows(user_id):
        out = []
        for r in rows.values():
            b = r["body"]
            out.append({"id": r["id"], "name": r["name"], "instrument_token": r["instrument_token"],
                        "updated_at": r["updated_at"], "kind": b.get("kind"), "question": b.get("question"),
                        "instrument": b.get("instrument"), "summary": b.get("summary"), "tf": b.get("tf"),
                        "pinned": b.get("pinned"), "group": b.get("group"), "folder": b.get("folder")})
        return out

    def list_runs(user_id):
        last = {i: (r["body"].get("experiments") or [{}])[-1] for i, r in rows.items() if r["user_id"] == user_id}
        return [{"id": i, **{k: e.get(k) for k in ("v", "series", "stats", "verdict")}} for i, e in last.items()]

    monkeypatch.setattr(db, "save_strategy", save_strategy)
    monkeypatch.setattr(db, "get_strategy", lambda u, sid: dict(rows[sid]) if sid in rows else None)
    monkeypatch.setattr(db, "list_notebook_rows", list_rows)
    monkeypatch.setattr(db, "list_notebook_runs", list_runs)
    monkeypatch.setattr(db, "delete_strategy", lambda u, sid: rows.pop(sid, None))
    monkeypatch.setattr(db, "count_usage", lambda u, kind, since: len(usage))
    monkeypatch.setattr(db, "add_usage", lambda u, kind: usage.append(kind))
    monkeypatch.setattr(main, "markets", Registry(KiteService(), CoinbaseProvider(transport=wavy_coinbase()), yahoo=Yahoo(transport=fake_yahoo())))
    profile = {"id": "user-1", "_plan": "pro", "plan": "pro"}
    main.app.dependency_overrides[main.current_profile] = lambda: profile
    client = TestClient(main.app)
    client.rows, client.usage, client.profile = rows, usage, profile
    yield client
    main.app.dependency_overrides.clear()


def test_markets_catalogue(api):
    m = {x["id"]: x for x in api.get("/markets").json()}
    assert m["CRYPTO"]["status"] == "live" and m["IN"]["status"] == "offline" and m["US"]["status"] == "live"
    assert all(m[x]["status"] == "live" for x in ("UK", "EU", "JP", "FX"))
    assert m["CRYPTO"]["max_days"]["5m"] == 30


def test_search_and_instrument(api):
    hits = api.get("/instruments/search", params={"q": "btc", "market": "crypto"}).json()
    assert hits[0]["id"] == "CRYPTO:BTC-USD"
    assert api.get("/instruments/CRYPTO:ETH-USD").json()["symbol"] == "ETH/USD"
    assert api.get("/instruments/CRYPTO:NOPE-USD").status_code == 404
    vod = api.get("/instruments/UK:VOD.L").json()
    assert vod["name"] == "VODAFONE GROUP PLC" and vod["currency"] == "GBP" and vod["market"] == "UK"
    assert api.get("/instruments/XX:ABC").status_code == 400


def test_notebook_experiments_flow(api):
    nb = api.post("/notebooks", json={"name": "Trend follower", "question": "Does the 10/30 cross work on BTC?",
                                      "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    assert nb["instrument"]["symbol"] == "BTC/USD" and nb["experiments"] == []

    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 1500, "label": "First try"})
    assert r.status_code == 200, r.text
    exp = r.json()["experiment"]
    assert exp["v"] == 1 and exp["label"] == "First try"
    assert exp["verdict"]["verdict"] in ("edge", "mixed", "luck", "not_enough", "no_edge")
    assert len(exp["series"]["t"]) <= 240 and len(exp["series"]["t"]) == len(exp["series"]["equity"])
    assert exp["instrument"]["currency"] == "USD"
    assert any(i["label"] == "Exchange fee" for i in exp["costs"]["items"])
    assert exp["stats"]["n"] > 0

    # change the rules, run again: v2, and the list shows the summary
    tighter = {**EMA, "risk": {**EMA["risk"], "sl": 2}}
    api.put(f"/notebooks/{nb['id']}", json={"strategy": tighter, "notes": "Tighter stop next"})
    exp2 = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 1500}).json()["experiment"]
    # no label typed: the label says what changed (it was "Experiment v2" before labels described the change)
    assert exp2["v"] == 2 and exp2["label"] == "Stop loss 4% → 2%" and exp2["strategy"]["risk"]["sl"] == 2
    assert exp["label"] == "First try"
    listed = api.get("/notebooks").json()
    assert listed[0]["summary"]["experiments"] == 2 and listed[0]["question"].startswith("Does")
    full = api.get(f"/notebooks/{nb['id']}").json()
    assert [e["v"] for e in full["experiments"]] == [1, 2] and full["notes"] == "Tighter stop next"

    api.delete(f"/notebooks/{nb['id']}/experiments/1")
    assert [e["v"] for e in api.get(f"/notebooks/{nb['id']}").json()["experiments"]] == [2]
    assert len(api.usage) == 2


def test_uploaded_csv_experiment(api):
    nb = api.post("/notebooks", json={"name": "My data", "strategy": EMA}).json()
    bars = [{"t": f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}", "o": 100, "h": 101 + (i % 7), "l": 99,
             "c": 100 + 8 * math.sin(i / 6), "v": 0} for i in range(300)]
    r = api.post(f"/notebooks/{nb['id']}/experiments",
                 json={"bars": bars, "upload": {"name": "GOLD futures", "currency": "USD", "step": 0.01}})
    assert r.status_code == 200, r.text
    exp = r.json()["experiment"]
    assert exp["instrument"]["market"] == "CSV" and exp["instrument"]["symbol"] == "GOLD futures"
    assert exp["candles"] == 240        # the first 60 candles warm up the indicators


def test_bad_upload_is_explained(api):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA}).json()
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"bars": [{"t": "yesterday", "o": 1, "h": 1, "l": 1, "c": 1}]})
    assert r.status_code == 400 and "date" in r.json()["detail"]["message"]


def test_old_saved_strategy_opens_as_notebook(api):
    sid = str(uuid.uuid4())
    api.rows[sid] = {"id": sid, "user_id": "user-1", "name": "Old one", "body": EMA, "instrument_token": 256265,
                     "updated_at": db.now_iso()}
    nb = api.get(f"/notebooks/{sid}").json()
    assert nb["kind"] == "notebook" and nb["question"] == "Old one" and nb["strategy"]["name"] == "Trend follower"
    assert nb["instrument"] == {"id": "IN:256265"}
    assert api.get("/notebooks").json()[0]["instrument"] == {"id": "IN:256265"}


def test_backtest_limit(api):
    api.profile["_plan"] = "free"
    api.usage.extend(["backtest"] * 5)             # (updated on purpose, FREE-TIER: Free's 5 backtests a month)
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    assert r.status_code == 402 and r.json()["detail"]["code"] == "backtest_limit"
    msg = r.json()["detail"]["message"]
    assert msg.startswith("You've used all 5 backtests this month. The count starts again on ") and "Basic gives 100 a month." in msg   # DP2-022
    # while no plan can be bought, the prompt says how to get early access instead of pointing at a checkout
    assert msg.endswith("Paid plans open soon; ask us at support@stratlab.studio for early access.") or r.json()["detail"]["payments"]


def test_no_instrument_runs_on_the_default(api):
    """Nothing picked: the run uses the default instrument (the first the market picker offers) and says which.
    (It used to refuse with no_instrument and send the person to the picker.)"""
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA}).json()
    first = main.markets.defaults()[0]
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["defaulted"] == first["symbol"] and body["instrument"]["id"] == first["id"]
    assert body["experiment"]["instrument"]["id"] == first["id"]
    assert api.get(f"/notebooks/{nb['id']}").json()["instrument"]["id"] == first["id"]     # kept for the next run


def test_needs_an_instrument_when_no_market_offers_one(api, monkeypatch):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA}).json()
    monkeypatch.setattr(main.markets, "defaults", lambda: [])
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "no_instrument"


def test_unchanged_rerun_is_refused_and_costs_nothing(api):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    assert api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365}).status_code == 200
    used = len(api.usage)
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365, "label": "again"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "unchanged" and "v1" in r.json()["detail"]["message"]
    assert len(api.usage) == used                                              # no experiment spent
    assert [e["v"] for e in api.get(f"/notebooks/{nb['id']}").json()["experiments"]] == [1]
    # renaming the notebook changes nothing tested; a different period does
    api.put(f"/notebooks/{nb['id']}", json={"name": "renamed", "strategy": {**EMA, "name": "renamed"}})
    assert api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365}).status_code == 409
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 730})
    assert r.status_code == 200 and r.json()["experiment"]["label"] == "1 year → 2 years"


def test_a_rerun_on_a_later_day_is_allowed(api):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    row = api.rows[nb["id"]]
    row["body"]["experiments"][-1]["created_at"] = "2020-01-01T00:00:00+00:00"     # run on an earlier day
    # ...on that day's candles: "newer candles" is said only when the candles are newer (R11C-017)
    row["body"]["experiments"][-1]["range"]["to"] = "2020-01-01T00:00:00+00:00"
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    assert r.status_code == 200 and r.json()["experiment"]["label"] == "Same setup, newer candles"


def test_labels_describe_the_change():
    from app import research
    base = {"instrument": {"id": "CRYPTO:BTC-USD", "symbol": "BTC/USD", "currency": "USD"}, "days": 365,
            "strategy": Strategy(**EMA).model_dump()}
    assert research.describe_change(None, base) == "First run"
    fx = {**base, "instrument": {"id": "FX:EURUSD=X", "symbol": "EUR/USD", "currency": "USD"}}
    assert research.describe_change(base, fx) == "BTC/USD → EUR/USD"
    s = Strategy(**EMA).model_dump()
    s["risk"].update(slippage=0.5, brokerage=20)
    s["entry"][0]["r"]["p"] = 40
    costly = {**base, "strategy": s}
    assert research.describe_change(base, costly) == "EMA 30 → EMA 40; Brokerage $0 → $20; Slippage 0.05% → 0.5%"
    inr = {**costly, "instrument": {"id": "IN:1", "symbol": "NIFTY 50", "currency": "INR"}}
    s2 = {**s, "risk": {**s["risk"], "capital": 500000}}
    assert "Capital ₹10,000 → ₹5,00,000" in research.describe_change(inr, {**inr, "strategy": s2})


def test_new_notebooks_get_distinct_names(api):
    a = api.post("/notebooks", json={"name": "Ride the trend", "strategy": EMA}).json()
    b = api.post("/notebooks", json={"name": "Ride the trend", "strategy": EMA}).json()
    c = api.post("/notebooks", json={"name": "Ride the trend", "strategy": EMA}).json()
    assert [a["name"], b["name"], c["name"]] == ["Ride the trend", "Ride the trend 2", "Ride the trend 3"]


def test_us_stock_backtest_uses_us_costs(api):
    nb = api.post("/notebooks", json={"name": "SPY trend", "question": "Does a 10/30 cross work on SPY?",
                                      "strategy": EMA, "instrument": "US:SPY"}).json()
    assert nb["instrument"]["market"] == "US" and nb["instrument"]["currency"] == "USD"
    r = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 1500})
    assert r.status_code == 200, r.text
    exp = r.json()["experiment"]
    labels = {i["label"] for i in exp["costs"]["items"]}
    assert exp["stats"]["n"] > 0 and ("SEC fee" in labels or "FINRA fee" in labels)


def test_basket_robustness_check(api):
    nb = api.post("/notebooks", json={"name": "Trend follower", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 1500})
    r = api.post(f"/notebooks/{nb['id']}/experiments/1/basket")
    assert r.status_code == 200, r.text
    b = r.json()["basket"]
    ids = [row["id"] for row in b["rows"]]
    # its own instrument is left out, and coins the exchange doesn't list are skipped
    assert ids and "CRYPTO:BTC-USD" not in ids and set(ids) <= {"CRYPTO:ETH-USD", "CRYPTO:SOL-USD"}
    assert b["tested"] >= 1 and b["status"] in ("pass", "warn", "fail") and b["headline"]
    tested = [row for row in b["rows"] if "error" not in row]
    assert all({"ret", "buy_hold", "n", "win"} <= row.keys() for row in tested)
    # the whole check counts as one test, and is kept on the experiment
    assert len(api.usage) == 2
    assert api.get(f"/notebooks/{nb['id']}").json()["experiments"][0]["basket"]["headline"] == b["headline"]
    assert api.post(f"/notebooks/{nb['id']}/experiments/9/basket").status_code == 404


def test_walkforward(api):
    nb = api.post("/notebooks", json={"name": "Trend follower", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 1500})
    r = api.post(f"/notebooks/{nb['id']}/experiments/1/walkforward")
    assert r.status_code == 200, r.text
    w = r.json()["walkforward"]
    assert w["status"] in ("pass", "warn", "fail") and w["headline"] and w["total"] == len(w["windows"]) >= 3
    first, last = w["windows"][0], w["windows"][-1]
    assert first["train_to"] == first["test_from"] and first["test_to"] <= w["windows"][1]["test_from"]
    assert all(len(x["chosen"]) == 2 and x["chosen"][0]["label"] == "EMA" for x in w["windows"])   # both lengths re-tuned
    assert last["test_to"] == w["to"] and w["grid_size"] == 25
    assert len(w["series"]["t"]) == len(w["series"]["wf"]) == len(w["series"]["fixed"]) and w["series"]["wf"][0] == 0
    # stitched curve ends at the compounded return of the unseen blocks
    assert abs(w["series"]["wf"][-1] - w["wf_ret"]) < 0.05
    assert len(api.usage) == 2
    assert api.get(f"/notebooks/{nb['id']}").json()["experiments"][0]["walkforward"]["headline"] == w["headline"]


def test_walkforward_has_no_efficiency_on_short_tuning_stretches():
    # 400 daily candles: each tuning stretch is about 4 months, whose compounded yearly return isn't compared
    import math
    from app.engine import walkforward
    from app.models import Strategy
    from tests.test_engine import bars_from
    s = Strategy(**{k: EMA[k] for k in ("entry", "exit", "risk")})
    closes = [100 * 1.003 ** i * (1 + 0.1 * math.sin(i / 8)) for i in range(1500)]
    out = walkforward.run(bars_from(closes[:400]), s, 50)
    assert out["wf_ret"] > 0 and out["efficiency"] is None and "under half a year" in out["detail"]
    long = walkforward.run(bars_from(closes), s, 50)
    assert long["efficiency"] is not None and "half a year" not in long["detail"]


def test_walkforward_skips_rules_with_nothing_to_tune():
    from app.engine import walkforward
    from app.models import Strategy
    from tests.test_engine import bars_from
    bars = bars_from([100 + (i % 30) for i in range(400)])
    s = Strategy(entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 110}}], exit=[], risk=EMA["risk"])
    out = walkforward.run(bars, s, 50)
    assert out["status"] == "skip" and "nothing" in out["detail"].lower()
    short = Strategy(**{k: EMA[k] for k in ("entry", "exit", "risk")})
    assert walkforward.run(bars[:120], short, 50)["status"] == "skip"


def test_pin_and_duplicate(api):
    a = api.post("/notebooks", json={"name": "First", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    b = api.post("/notebooks", json={"name": "Second", "strategy": EMA}).json()
    api.post(f"/notebooks/{a['id']}/experiments", json={"days": 1500})
    api.put(f"/notebooks/{b['id']}", json={"pinned": True})
    listed = api.get("/notebooks").json()
    assert listed[0]["id"] == b["id"] and listed[0]["pinned"] and not listed[1]["pinned"]
    api.put(f"/notebooks/{b['id']}", json={"name": "Renamed"})           # an unrelated edit keeps the pin
    assert api.get(f"/notebooks/{b['id']}").json()["pinned"] is True
    copy = api.post(f"/notebooks/{a['id']}/duplicate").json()
    assert copy["name"] == "First (copy)" and copy["experiments"] == [] and copy["id"] != a["id"]
    assert copy["strategy"]["entry"] == api.get(f"/notebooks/{a['id']}").json()["strategy"]["entry"]
    assert copy["instrument"]["symbol"] == "BTC/USD"


def test_an_edit_made_while_a_run_is_in_progress_is_kept(api, monkeypatch):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    real = main.run_test

    def slow(profile, strategy, req):
        out = real(profile, strategy, req)
        api.put(f"/notebooks/{nb['id']}", json={"name": "x", "notes": "edited meanwhile", "strategy": {**EMA, "name": "edited"}})
        return out

    monkeypatch.setattr(main, "run_test", slow)
    assert api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365}).status_code == 200
    got = api.get(f"/notebooks/{nb['id']}").json()
    assert got["notes"] == "edited meanwhile" and got["strategy"]["name"] == "edited"
    assert [e["v"] for e in got["experiments"]] == [1] and got["summary"]["experiments"] == 1



def test_two_overlapping_runs_get_distinct_versions(api, monkeypatch):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    real, inner = main.run_test, []

    def slow(profile, strategy, req):
        out = real(profile, strategy, req)
        if not inner:                     # a second tab's run starts and finishes while this one runs
            inner.append(None)
            inner[0] = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 400, "label": "second tab"}).json()
        return out

    monkeypatch.setattr(main, "run_test", slow)
    first = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365, "label": "first tab"}).json()
    assert inner[0]["experiment"]["v"] == 1 and first["experiment"]["v"] == 2      # both counted v1 when they started
    got = api.get(f"/notebooks/{nb['id']}").json()
    assert [(e["v"], e["label"]) for e in got["experiments"]] == [(1, "second tab"), (2, "first tab")]

def test_basket_and_walkforward_results_keep_an_edit_made_meanwhile(api, monkeypatch):
    nb = api.post("/notebooks", json={"name": "x", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365})
    edit = lambda *a, **k: api.put(f"/notebooks/{nb['id']}", json={"name": "x", "notes": "edited meanwhile", "strategy": EMA})  # noqa: E731
    real_basket, real_wf = main.basket.run, main.walkforward.run

    def basket_run(*a, **k):
        out = real_basket(*a, **k)
        edit()
        return out

    def wf_run(*a, **k):
        out = real_wf(*a, **k)
        edit()
        return out

    monkeypatch.setattr(main.basket, "run", basket_run)
    monkeypatch.setattr(main.walkforward, "run", wf_run)
    for path, key in (("basket", "basket"), ("walkforward", "walkforward")):
        api.put(f"/notebooks/{nb['id']}", json={"name": "x", "notes": "before", "strategy": EMA})
        r = api.post(f"/notebooks/{nb['id']}/experiments/1/{path}")
        assert r.status_code == 200, r.text
        got = api.get(f"/notebooks/{nb['id']}").json()
        assert got["notes"] == "edited meanwhile" and got["experiments"][0][key]


def test_unchanged_compares_a_group_and_the_period_as_asked_for():
    from app import research
    s = Strategy(**EMA)
    now = datetime.now().isoformat()
    group = {"v": 1, "created_at": now, "strategy": s.model_dump(), "instrument": {"id": "GROUP:g1"}, "days": 365, "req_days": 365}
    assert research.unchanged([group], s, "GROUP:g1", 365, now) == 1
    assert research.unchanged([group], s, None, 365, now) is None
    capped = {**group, "instrument": {"id": "CRYPTO:BTC-USD"}, "days": 90, "req_days": 1825}      # 5 years asked, 90 days held
    assert research.unchanged([capped], s, "CRYPTO:BTC-USD", 1825, now) == 1
    assert research.unchanged([capped], s, "CRYPTO:BTC-USD", 90, now) is None


def test_a_run_whose_figures_contradict_each_other_is_never_summarised():
    # R38-001: a run saved by an older version that says the account emptied and then lists trades opened after it is
    # hidden on its own page, yet the notebook list summarised it as "Capital lost (-100.0%)". The summary uses the same
    # test as the page (verdict.legacy_emptied, the twin of legacyRun.ts's isLegacyEmptied)
    from app import research
    from app.engine.verdict import legacy_emptied
    trade = lambda a, b, why="Stop": {"entry_t": a, "exit_t": b, "why": why, "pnl": -1.0}     # noqa: E731
    legacy = {"v": 3, "label": "v3", "verdict": {"verdict": "no_edge"}, "strategy": {"risk": {"capital": 500000}},
              "stats": {"ret": -100.0, "emptied_on": "2022-05-09", "n": 3014},
              "trades": [trade("2022-05-02", "2022-05-09", "Account emptied"), trade("2022-06-01", "2022-06-03")]}
    fine = {**legacy, "v": 4, "label": "v4", "trades": legacy["trades"][:1]}
    assert legacy_emptied(legacy) and not legacy_emptied(fine)
    # stored before accounts stopped at zero (no emptied_on yet, ret past -100%): read as the page reads it
    raw = {**legacy, "stats": {"ret": -352.6, "pnl": -1763044.0, "mdd": -352.6}, "series": {"t": ["2022-05-09", "2022-06-03"], "equity": [-1.0, -2.0]}}
    assert legacy_emptied(raw)
    s = research.summary([fine, legacy])
    assert s["last_legacy"] is True and s["last_return"] is None and s["last_verdict"] is None and s["experiments"] == 2
    assert research.summary([legacy, fine]) == {"experiments": 2, "last_verdict": "no_edge", "last_label": "v4", "last_return": -100.0, "last_legacy": False}


def test_a_notebooks_last_run_is_drawn_small_and_a_folder_is_a_name_on_it(api):
    """web249, page 65: every idea against holding on one page, from its last run alone, and folders of the person's own."""
    nb = api.post("/notebooks", json={"name": "Small", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    empty = api.post("/notebooks", json={"name": "Untested", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}).json()
    e = api.post(f"/notebooks/{nb['id']}/experiments", json={"days": 730}).json()["experiment"]
    got = api.get("/notebooks/lines").json()["runs"]
    assert set(got) == {nb["id"]} and empty["id"] not in got
    r = got[nb["id"]]
    assert r["v"] == 1 and 2 <= len(r["t"]) <= 160 and len(r["t"]) == len(r["own"]) == len(r["hold"]) and r["own"][0] == r["hold"][0] == 0
    assert r["ret"] == round(e["stats"]["ret"], 4) and r["n"] == e["stats"]["n"] and [c["status"] for c in r["checks"]] == [c["status"] for c in e["verdict"]["checks"]]
    assert 0 < r["split"] < len(r["t"]) and r["t"][0] == e["series"]["t"][0][:10] and r["t"][-1] == e["series"]["t"][-1][:10]
    # a folder: named, listed, kept by a copy and by a change of something else, and taken off again
    assert api.put(f"/notebooks/{nb['id']}", json={"folder": "  Dips   to buy "}).json()["folder"] == "Dips to buy"
    api.put(f"/notebooks/{nb['id']}", json={"pinned": True})
    assert {n["name"]: n["folder"] for n in api.get("/notebooks").json()} == {"Small": "Dips to buy", "Untested": None}
    assert api.post(f"/notebooks/{nb['id']}/duplicate").json()["folder"] == "Dips to buy"
    assert api.put(f"/notebooks/{nb['id']}", json={"folder": ""}).json()["folder"] is None
    assert api.put(f"/notebooks/{nb['id']}", json={"folder": "x" * 41}).status_code == 422
