"""feat108: the public investor pages (individuals named above 1% in the most companies, one page each) and the formula screener (a screen
written as a formula over stored fundamentals and the breadth run's price indicators, ready-made scans, saved screens by plan and their daily
new-match messages)."""
import json
import re
from datetime import datetime, timezone

import pytest

from app import main  # noqa: F401,I001  (first: the app wires the modules)
from app import db, formula_screen as FS, investors as I, screens, shareholders as S, stock_alerts
from app.plans import PLANS
from tests import fake_shp as F
from tests import test_breadth as TB
from tests import world as W
from tests.test_breadth import mem  # noqa: F401  (the breadth tests' in-memory database and market)
from tests.fake_db import headers

ADVICE = re.compile(r"\b(buy|sell|superstar|copy|smart money|portfolio returns?|best|top investor|cheap|expensive|undervalued)\b", re.I)


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    I.forget()
    FS.forget()
    yield world
    world["close"]()
    S.forget()
    I.forget()
    FS.forget()


def _filing(sym: str, quarter: str, filed: str, holders: list[tuple[str, str, float]], group: str = "public"):
    """Store one company's quarter as the job would: [(name, kind, pct)]."""
    S.store(sym, {"symbol": sym, "quarter": quarter, "rec": f"{sym}-{quarter}", "url": f"https://nsearchives.nseindia.com/corporate/xbrl/{sym}.xml",
                  "filed": filed, "name": sym},
            {"name": f"{sym.title()} Ltd", "holders": [{"name": n, "kind": k, "group": group, "shares": int(p * 1000), "pct": p} for n, k, p in holders]})


# ---------- investors: the rule ----------
def test_names_are_merged_by_a_rule_and_an_ambiguous_short_name_stays_alone():
    assert I.compatible("ASHISH KACHOLIA".split(), "ASHISH RAMESHCHANDRA KACHOLIA".split())
    assert I.compatible("ASHISH R KACHOLIA".split(), "ASHISH RAMESHCHANDRA KACHOLIA".split())
    assert not I.compatible("ASHISH K KACHOLIA".split(), "ASHISH RAMESHCHANDRA KACHOLIA".split())
    assert not I.compatible("REKHA JHUNJHUNWALA".split(), "RAKESH JHUNJHUNWALA".split())
    groups = I.merge_names(["ASHISH KACHOLIA", "ASHISH R KACHOLIA", "ASHISH RAMESHCHANDRA KACHOLIA", "MUKUL AGRAWAL", "MUKUL MAHAVIR AGRAWAL",
                            "RAJESH KUMAR SHAH", "RAJESH MANILAL SHAH", "RAJESH SHAH"])
    as_sets = sorted(sorted(g) for g in groups)
    assert ["ASHISH KACHOLIA", "ASHISH R KACHOLIA", "ASHISH RAMESHCHANDRA KACHOLIA"] in as_sets
    assert ["MUKUL AGRAWAL", "MUKUL MAHAVIR AGRAWAL"] in as_sets
    # "RAJESH SHAH" fits two different people: it is not guessed into either
    assert ["RAJESH SHAH"] in as_sets and ["RAJESH KUMAR SHAH"] in as_sets and ["RAJESH MANILAL SHAH"] in as_sets


def test_the_list_is_individuals_in_the_most_companies(w):
    for sym in ("AAA", "BBB", "CCC"):
        _filing(sym, "2026-09-30", "2026-10-20T10:00", [("Ashish Rameshchandra Kacholia" if sym == "AAA" else "ASHISH KACHOLIA", "Individual", 2.5),
                                                        ("Some Fund", "Mutual fund", 5.0), ("Mr. Vijay Kedia", "Individual", 1.2)])
    _filing("DDD", "2026-09-30", "2026-10-25T10:00", [("Vijay Kishanlal Kedia", "Individual", 1.1), ("Meena Insider", "Director or relative", 3.0)])
    _filing("EEE", "2026-09-30", "2026-10-21T10:00", [("Meena Insider", "Director or relative", 3.0), ("Solo Person", "Individual", 4.0),
                                                      ("ABC HUF", "HUF", 2.0)])
    _filing("FFF", "2026-09-30", "2026-10-21T10:00", [("Meena Insider", "Director or relative", 3.0), ("ABC HUF", "HUF", 2.0)])
    rows = I.people()
    assert [(r["name"], r["companies"], r["slug"]) for r in rows] == [("Vijay Kedia", 4, "vijay-kedia"), ("Ashish Kacholia", 3, "ashish-kacholia")]
    assert rows[0]["filed"] == "2026-10-25"
    # a fund, an HUF, a director's holding, and a person in one company only, are not on it
    assert not any(n in json.dumps(rows) for n in ("Some Fund", "HUF", "Meena", "Solo"))


def test_the_pages_canonical_breadcrumbs_structured_data_etag_and_sitemap(w, monkeypatch):
    F.seed(also={"RELIANCE": "SAFARI"})
    # 31 Dec 2026: a holding links to its company's page only when there is one, so the two are on this world's list of companies as they are live
    from app import stock_pages
    listed = stock_pages.companies
    more = {s: {"name": s, "sym": s, "bse": None} for s in ("XPROINDIA", "SAFARI")}
    monkeypatch.setattr(stock_pages, "companies", lambda region: stock_pages.Listed({**listed(region), **more}) if region == "IN" else listed(region))
    c = w["client"]
    r = c.get("/investors/in")
    assert r.status_code == 200 and r.headers["etag"].startswith('W/"') and "script-src 'self'" in r.headers["content-security-policy"]
    t = r.text
    assert '<link rel="canonical" href="https://stratlab.studio/investors/in">' in t and '"@type": "ItemList"' in t and '"BreadcrumbList"' in t
    assert '<a href="/investors/in/ashish-kacholia">Ashish Kacholia</a>' in t and "/investors/sort.js?v=" in t
    assert c.get("/investors/in", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    p = c.get("/investors/in/ashish-kacholia")
    assert p.status_code == 200
    t = p.text
    assert '<link rel="canonical" href="https://stratlab.studio/investors/in/ashish-kacholia">' in t
    assert 'data-crumbs><a href="/investors/in">Investors</a> › Ashish Kacholia' in t and '"@type": "Dataset"' in t and '"Person"' in t
    assert "holds above 1% in the latest shareholding filing" in t
    # every company, its stake, the quarter before, the change, the status, the filing's quarter and day, and a link to its page
    for col in ("Company", "Stake", "Quarter before", "Change", "Status", "Filing quarter", "Filed"):
        assert f'<button type="button">{col}</button>' in t
    assert t.count('data-sortable') == 1 and 'href="/stocks/in/XPROINDIA"' in t and 'href="/stocks/in/SAFARI"' in t and "30 Jun 2026" in t
    assert 'invest/holders?investor=ashish-kacholia' in t and "Follow this holder" in t
    main_text = re.sub(r"<[^>]+>", " ", t[t.index("<main"):t.index("</main>")])
    assert not ADVICE.search(main_text), ADVICE.search(main_text)
    assert c.head("/investors/in/ashish-kacholia").status_code == 200
    assert c.get("/investors/in/nobody-here").status_code == 404 and c.get("/investors/us/ashish-kacholia").status_code == 404
    assert c.get("/investors", follow_redirects=False).headers["location"] == "/investors/in"
    js = c.get("/investors/sort.js")
    assert js.status_code == 200 and "aria-sort" in js.text
    assert "https://stratlab.studio/sitemaps/investors.xml" in c.get("/sitemap.xml").text
    xml = c.get("/sitemaps/investors.xml").text
    assert "<loc>https://stratlab.studio/investors/in</loc><lastmod>2026-07-21</lastmod>" in xml
    assert "<loc>https://stratlab.studio/investors/in/ashish-kacholia</loc><lastmod>2026-07-21</lastmod>" in xml


def test_the_change_new_and_exited_lines(w):
    _filing("AAA", "2026-06-30", "2026-07-20T10:00", [("Vijay Kedia", "Individual", 2.0)])
    _filing("AAA", "2026-09-30", "2026-10-20T10:00", [("Vijay Kedia", "Individual", 2.6)])
    _filing("BBB", "2026-06-30", "2026-07-20T10:00", [("Vijay Kedia", "Individual", 1.5)])
    _filing("BBB", "2026-09-30", "2026-10-22T10:00", [("Other Person", "Individual", 1.5)])
    _filing("CCC", "2026-06-30", "2026-07-20T10:00", [("Other Person", "Individual", 1.5)])
    _filing("CCC", "2026-09-30", "2026-10-23T10:00", [("Vijay Kedia", "Individual", 1.1), ("Other Person", "Individual", 1.5)])
    _filing("DDD", "2026-09-30", "2026-10-23T10:00", [("Vijay Kedia", "Individual", 3.0)])
    person = I.find("vijay-kedia")
    got = I.holdings_of(person)
    by = {r["symbol"]: r for r in got["rows"]}
    assert by["AAA"]["status"] == "Up" and by["AAA"]["pct_change"] == 0.6
    assert by["BBB"]["status"] == "No longer above 1%" and by["BBB"]["pct"] is None
    assert by["CCC"]["status"] == "New above 1%"
    assert (got["held"], got["new"], got["exited"]) == (3, 1, 1)
    page = I.render(person, got)
    assert "▲ 0.60 pts" in page and "chg-up" in page and "No longer above 1%" in page


def test_follow_this_holder_from_the_app(w):
    F.seed()
    c = w["client"]
    r = c.get("/invest/investors/ashish-kacholia", headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["names"] == ["ASHISH KACHOLIA"] and r.json()["label"] == "Ashish Kacholia"
    assert c.get("/invest/investors/nobody", headers=headers("free-token")).status_code == 404
    # following is Basic's (Free sees the lock), and asks for a message on every new filing that lists the holder
    assert c.put("/invest/holders/follow", json={"label": "Ashish Kacholia", "names": ["ASHISH KACHOLIA"], "every": True},
                 headers=headers("free-token")).status_code == 402
    r = c.put("/invest/holders/follow", json={"label": "Ashish Kacholia", "names": ["ASHISH KACHOLIA"], "every": True}, headers=headers("basic-token"))
    assert r.status_code == 200 and r.json()["item"]["every"] is True
    line = S.change_line("Ashish Kacholia", "Safari", "SAFARI", {"shares": 10, "pct": 1.84}, {"shares": 10, "pct": 1.84}, "2026-09-30", every=True)
    assert line == "Ashish Kacholia: unchanged in Safari (SAFARI) at 1.84% (quarter to 30 Sep 2026)"
    assert S.change_line("A", "B", "C", {"shares": 10, "pct": 1.84}, {"shares": 10, "pct": 1.84}, "2026-09-30") is None


# ---------- the formula screener: reading formulas ----------
def test_formulas_read_and_unknown_fields_get_suggestions():
    got = FS.check("roce > 20 and sales growth 3y > 15 AND debt to equity < 0.5 and close > sma(200)")
    assert got["formula"] == "ROCE > 20 AND Sales growth 3Y > 15 AND Debt to equity < 0.5 AND Close > SMA(200)"
    assert got["fields"] == ["roce", "sales_cagr_3y", "debt_equity", "close", "sma200"]
    assert FS.check("(RSI < 30 OR rsi(7) < 20) and market cap >= 5000")["formula"] == "(RSI(14) < 30 OR RSI(7) < 20) AND Market cap >= 5000"
    assert FS.check("ROCE>20%")["formula"] == "ROCE > 20"
    assert FS.check("Change 1D > -2 and 52W high distance > -5")["formula"] == "Change 1D > -2 AND 52W high distance > -5"
    with pytest.raises(FS.FormulaError, match=r"Unknown field “ROCCE”\. Did you mean ROCE"):
        FS.check("ROCCE > 20")
    for bad, why in (("Close > SMA(30)", "isn't worked out"), ("ROCE > 20 AND", "missing a side"), ("1 > 2", "two numbers"),
                     ("(ROCE > 20", "never closed"), ("ROCE 20", "comparison sign is missing"), ("__import__('os').system('x')", "can't be read|Unknown|can only open"),
                     ("ROCE > 20; drop", "can't be read"), ("", "Write a formula"), ("ROCE > 1" + " AND ROCE > 1" * 20, "up to 20"),
                     ("x" * 700, "up to 600")):
        with pytest.raises(FS.FormulaError, match=why):
            FS.check(bad)


def test_ready_made_scans_are_data_that_read_with_neutral_names():
    scans = FS.ready_made()
    assert 45 <= len(scans) <= 60 and len({s["id"] for s in scans}) == len(scans)
    for s in scans:
        assert FS.check(s["formula"])["formula"] == s["formula"], s
        assert not ADVICE.search(s["name"]) and not re.search(r"\b(winners?|strong|great|quality|gems?|multibagger)\b", s["name"], re.I), s["name"]
    assert any(s["name"] == "Price above its 200-day average and RSI under 40" for s in scans)


def test_indicator_rows_from_daily_candles():
    bars = [{"t": f"2025-{1 + i // 28 % 12:02d}-{1 + i % 28:02d}", "o": 100 + i, "h": 101 + i, "l": 99 + i, "c": 100 + i, "v": 1000 + (5000 if i == 299 else 0)}
            for i in range(300)]
    row = dict(zip(FS.IND_KEYS, FS.indicator_row(bars)))
    assert row["c"] == 399 and row["sma200"] == pytest.approx(sum(range(300, 400)) / 100 * 1 if False else sum(100 + i for i in range(100, 300)) / 200)
    assert row["h52"] == 400 and row["l52"] == 99 + 48 and row["rsi14"] == 100.0 and row["va20"] == 1000 and row["v"] == 6000
    assert row["chg1"] == pytest.approx((399 / 398 - 1) * 100, abs=1e-4) and row["st"] is not None and row["st"] < 399
    assert FS.indicator_row(bars[:10]) is None


def _seed(region="IN"):
    rows = [{"symbol": "AAA", "name": "Aaa Ltd", "market_cap": 9000.0, "price": 120.0, "roce": 25.0, "roe": 18.0, "sales_cagr_3y": 20.0, "debt_equity": 0.2,
             "pe": 22.0, "price_at": "2026-12-01"},
            {"symbol": "BBB", "name": "Bbb Ltd", "market_cap": 50000.0, "price": 80.0, "roce": 30.0, "roe": 22.0, "sales_cagr_3y": 18.0, "debt_equity": 0.1,
             "pe": 40.0, "price_at": "2026-12-01"},
            {"symbol": "CCC", "name": "Ccc Ltd", "market_cap": 3000.0, "price": 50.0, "roce": 8.0, "roe": 6.0, "sales_cagr_3y": 2.0, "debt_equity": 1.5,
             "pe": 9.0, "price_at": "2026-12-01"}]
    db.set_setting(screens.INDEX_KEY + region, json.dumps({"at": "2026-12-01T13:00:00+00:00", "rows": rows}))
    screens._mem.clear()
    base = dict.fromkeys(FS.IND_KEYS)
    ind = {"AAA": {**base, "c": 120.0, "sma200": 100.0, "rsi14": 35.0, "h52": 125.0, "l52": 70.0, "v": 3000.0, "va20": 1000.0},
           "BBB": {**base, "c": 80.0, "sma200": 90.0, "rsi14": 45.0, "h52": 100.0, "l52": 60.0, "v": 900.0, "va20": 1000.0},
           "ZZZ": {**base, "c": 10.0, "sma200": 5.0, "rsi14": 30.0}}
    FS.save_snapshot(region, {s: [v[k] for k in FS.IND_KEYS] for s, v in ind.items()}, "2026-12-01")


def test_running_a_formula_over_fundamentals_and_price_indicators(w):
    _seed()
    got = FS.run("IN", "ROCE > 20 AND Close > SMA(200)")
    assert [r["symbol"] for r in got["rows"]] == ["AAA"] and got["total"] == 1 and got["prices_as_of"] == "2026-12-01"
    assert [c["label"] for c in got["columns"]] == ["Market cap", "Close", "ROCE", "SMA(200)"] and got["uses_prices"]
    got = FS.run("IN", "ROCE > 20", sort="pe", desc=True)
    assert [r["symbol"] for r in got["rows"]] == ["BBB", "AAA"]
    assert [r["symbol"] for r in FS.run("IN", "ROCE > 20")["rows"]] == ["BBB", "AAA"]          # the largest market value first
    # a stock the index doesn't have yet is screened on its prices; a missing value never matches
    assert [r["symbol"] for r in FS.run("IN", "RSI(14) <= 30")["rows"]] == ["ZZZ"]
    assert FS.run("IN", "Volume vs average > 2")["rows"][0]["vol_ratio"] == 3.0
    assert FS.run("IN", "52W high distance > -5")["rows"][0]["symbol"] == "AAA"
    c = w["client"]
    r = c.post("/research/formula/run", json={"region": "IN", "formula": "roe > 15 or pe < 10"}, headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["total"] == 3 and r.json()["formula"] == "ROE > 15 OR P/E < 10"
    r = c.post("/research/formula/run", json={"region": "IN", "formula": "ROCCE > 1"}, headers=headers("free-token"))
    assert r.status_code == 400 and "Did you mean ROCE" in r.json()["detail"]["message"]
    meta = c.get("/research/formula/meta", headers=headers("free-token")).json()
    assert len(meta["scans"]) >= 45 and any(f["label"] == "ROCE" for f in meta["fields"]) and meta["limit"] == 1 and meta["alerts"] is False
    assert meta["prices"]["IN"] == {"as_of": "2026-12-01", "stocks": 3}


def test_saved_formula_screens_by_plan(w):
    _seed()
    c = w["client"]
    body = {"name": "High ROCE", "region": "IN", "formula": "ROCE > 20"}
    r = c.post("/research/formula/saved", json=body, headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["count"] == 1 and r.json()["screen"]["matched_count"] == 2
    r = c.post("/research/formula/saved", json={**body, "name": "Two", "formula": "ROE > 1"}, headers=headers("free-token"))
    assert r.status_code == 402 and "keeps 1 saved formula screen" in r.json()["detail"]["message"] and "Basic gives 10" in r.json()["detail"]["message"]
    # the daily message is Basic's
    r = c.post("/research/formula/saved", json={**body, "notify": True}, headers=headers("free-token"))
    assert r.status_code == 402 and "Basic plan" in r.json()["detail"]["message"]
    for i in range(10):
        assert c.post("/research/formula/saved", json={"name": f"S{i}", "region": "IN", "formula": f"ROCE > {i}", "notify": True},
                      headers=headers("basic-token")).status_code == 200
    r = c.post("/research/formula/saved", json={"name": "S11", "region": "IN", "formula": "ROCE > 11"}, headers=headers("basic-token"))
    assert r.status_code == 402 and "Pro has no limit" in r.json()["detail"]["message"]
    for i in range(12):
        assert c.post("/research/formula/saved", json={"name": f"P{i}", "region": "IN", "formula": f"ROE > {i}"}, headers=headers("pro-token")).status_code == 200
    assert c.post("/research/formula/saved", json={"name": "dup", "region": "IN", "formula": "roe > 0"}, headers=headers("pro-token")).status_code == 400
    sid = c.get("/research/formula/saved", headers=headers("free-token")).json()["items"][0]["id"]
    assert c.put(f"/research/formula/saved/{sid}", json={**body, "formula": "ROCE > 28"}, headers=headers("free-token")).json()["screen"]["matched_count"] == 1
    assert c.delete(f"/research/formula/saved/{sid}", headers=headers("free-token")).json()["count"] == 0
    assert c.delete(f"/research/formula/saved/{sid}", headers=headers("free-token")).status_code == 404
    assert PLANS["free"]["formula_screens"] == 1 and PLANS["basic"]["formula_screens"] == 10 and PLANS["pro"]["formula_screens"] is None


def test_the_daily_new_match_message_runs_once_a_day(w):
    _seed()
    c = w["client"]
    assert c.post("/research/formula/saved", json={"name": "Low PE", "region": "IN", "formula": "P/E < 25", "notify": True},
                  headers=headers("basic-token")).status_code == 200
    assert c.post("/research/formula/saved", json={"name": "Quiet", "region": "IN", "formula": "P/E < 25"}, headers=headers("free-token")).status_code == 200
    sent: list = []
    now = datetime(2026, 12, 1, 13, 30, tzinfo=timezone.utc)
    profile_fn, allowed = (lambda uid: db.get_profile(uid)), (lambda p: main.allows(main.access_plan(p), "formula_alerts"))
    limit = lambda p: main.limit_of(p, "formula_screens")      # noqa: E731
    run = lambda: FS.daily("IN", now, profile_fn, allowed, limit, send=lambda p, s, b: sent.append((p["id"], s, b)) or ["push"])   # noqa: E731
    assert run() == 0 and not sent                          # nothing new since it was saved
    rows = json.loads(db.get_setting(screens.INDEX_KEY + "IN"))
    rows["rows"][1]["pe"] = 20.0                            # BBB now matches
    db.set_setting(screens.INDEX_KEY + "IN", json.dumps(rows))
    screens._mem.clear()
    screens._changed("IN")
    assert run() == 1 and len(sent) == 1 and sent[0][0] == "u-basic"
    assert "Formula screen “Low PE”: 1 company newly matches after the 1 Dec close: Bbb Ltd (BBB)" in sent[0][2]
    assert not ADVICE.search(sent[0][2])
    rows["rows"][2]["pe"] = 24.0                            # CCC was already in; a re-run the same day sends nothing more
    assert run() == 0 and len(sent) == 1
    assert stock_alerts.may_send([], now)


def test_describe_a_screen_through_the_ai_builder(w, monkeypatch):
    c = w["client"]
    r = c.post("/research/formula/describe", json={"text": "roce > 20 and pe < 15"}, headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["formula"] == "ROCE > 20 AND P/E < 15" and r.json()["used_ai"] is False and r.json()["usage"] is None
    asked = []
    monkeypatch.setattr(main, "ask_json", lambda system, text, max_tokens=2500: asked.append((system, text)) or
                        {"formula": "Close > SMA(200) AND RSI(14) < 40", "notes": ["Nothing left out."]})
    before = db.count_usage("u-free", "ai", main.month_start_iso())
    r = c.post("/research/formula/describe", json={"text": "price above the 200 day average and RSI under 40"}, headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["formula"] == "Close > SMA(200) AND RSI(14) < 40" and r.json()["used_ai"] is True
    assert "SMA(200)" in asked[0][0] and "Sales growth 3Y" in asked[0][0] and db.count_usage("u-free", "ai", main.month_start_iso()) == before + 1
    monkeypatch.setattr(main, "ask_json", lambda system, text, max_tokens=2500: {"formula": "Profitability > 3"})
    r = c.post("/research/formula/describe", json={"text": "profitable companies"}, headers=headers("free-token"))
    assert r.status_code == 200 and r.json()["formula"] == "Profitability > 3" and "Unknown field" in r.json()["error"]
    assert db.count_usage("u-free", "ai", main.month_start_iso()) == before + 1          # a formula that doesn't read costs nothing


def test_the_breadth_run_stores_the_indicator_rows(mem):
    """The breadth run (the existing daily job after the close) stores each stock's indicator row for the formula screens, from the candles it
    already read: the made-up three-stock market of the breadth tests."""
    TB.runner().run("IN", TB.IST_OPEN)
    got = json.loads(mem[FS.SNAP_KEY + "IN"])
    assert got["as_of"] == TB.LAST and set(got["rows"]) == {"UP", "DOWN", "FLAT"} and got["keys"] == list(FS.IND_KEYS)
    up = dict(zip(got["keys"], got["rows"]["UP"]))
    assert up["c"] == 100.0 + TB.N - 1 and up["sma200"] == sum(100.0 + i for i in range(TB.N - 200, TB.N)) / 200 and up["rsi14"] == 100.0
    flat = dict(zip(got["keys"], got["rows"]["FLAT"]))
    assert flat["chg1"] == pytest.approx(5.0) and flat["h52"] == 105.0


def test_the_formula_screen_limits_on_plans_match_the_server():
    """planFeatures.ts FORMULA_SCREENS (the comparison table's row and the plan lists) says plans.py's formula_screens."""
    from pathlib import Path
    ts = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "planFeatures.ts").read_text(encoding="utf-8")
    m = re.search(r"export const FORMULA_SCREENS\b[^=]*=\s*\{([^}]*)\}", ts)
    assert m
    for plan, p in PLANS.items():
        got = re.search(rf"\b{plan}:\s*(null|\d+)", m.group(1)).group(1)
        assert (None if got == "null" else int(got)) == p["formula_screens"], plan
    assert "${FORMULA_SCREENS.basic} saved formula screens" in ts and "${FORMULA_SCREENS.basic} saved formula screens with formula screen alerts" in ts
    assert "unlimited saved formula screens" in ts
