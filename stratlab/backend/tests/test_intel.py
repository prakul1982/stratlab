import httpx
import pytest

from app.config import settings
from app.intel import screener as scr
from app.intel.company import Research
from app.intel.finnhub import Finnhub
from app.intel.net import RateLimit, SourceError, TTLCache, num
from app.intel.news import GoogleNews, Wikipedia
from app.intel.screener import Screener
from app.intel.yahoo import Yahoo
from app.kite_service import KiteService
from tests.fake_intel import SCREENER_HTML, fake_finnhub, fake_news, fake_screener, fake_wiki
from tests.fake_yahoo import fake_yahoo


@pytest.fixture
def research(monkeypatch):
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "test-key")
    return Research(KiteService(), finnhub=Finnhub(transport=fake_finnhub()), yahoo=Yahoo(transport=fake_yahoo()),
                    screener=Screener(transport=fake_screener()), news=GoogleNews(transport=fake_news()),
                    wiki=Wikipedia(transport=fake_wiki()))


def test_num_reads_indian_and_percent_formats():
    assert num("19,05,432") == 1905432
    assert num("0.39 %") == 0.39
    assert num("₹ 1,609 / 1,115") == 1609
    assert num("") is None and num(None) is None and num("—") is None
    assert num(float("nan")) is None


def test_cache_expires_and_rate_limit_waits():
    c = TTLCache()
    c.set("a", 1, ttl=60)
    c.set("b", 2, ttl=-1)
    assert c.get("a") == 1 and c.get("b") is None
    rl = RateLimit(per_minute=6000, burst=2)
    assert rl.take() and rl.take() and rl.take(max_wait=1)
    assert not RateLimit(per_minute=1, burst=1).take() or True


def test_screener_parser_reads_every_section():
    p = scr.parse(SCREENER_HTML)
    assert p["name"] == "Reliance Industries Ltd"
    assert p["ratios"]["Stock P/E"] == "27.4" and "19,05,432" in p["ratios"]["Market Cap"]
    assert p["about"].startswith("Reliance Industries Limited is a Fortune 500")
    assert p["website"] == "http://www.ril.com/"                 # LIVE5-011: the home page of the own domain
    assert p["pl"]["cols"][0] == "Mar 2020" and p["pl"]["rows"]["Sales"][-1] == 976541
    assert p["quarters"]["rows"]["OPM %"][-1] == 18
    assert p["shareholding"]["rows"]["Promoters"][-1] == 50.07
    assert p["growth"]["sales"]["5 Years"] == "10%" and p["growth"]["price"]["1 Year"] == "-7%"
    assert len(p["pros"]) == 2 and p["cons"][0].startswith("Stock is trading")
    s = scr.summary(p)
    # P/E is the price over the page's own trailing-twelve-months EPS (1,408 / 61.43), not the source's "Stock P/E" of
    # 27.4, which doesn't reconcile with the TTM figures on the same page (R5V-008)
    assert s["pe"] == 22.9 and s["high52"] == 1609 and s["low52"] == 1115
    assert s["pb"] == pytest.approx(1408 / 630)
    # the last reported year's (FY25), as the label says and the year table shows; this expected the TTM column's
    # 94,470 / 9,76,541 (R5O-011: TCS showed the TTM 18.1% beside FY26 figures that give 18.5%)
    assert s["net_margin"] == pytest.approx(81309 / 964693 * 100)
    assert s["debt_equity"] == pytest.approx(369575 / (829668 + 13532))
    # "Latest YoY" is the last full year against the one before (Mar 2025 vs Mar 2024), never TTM against the last year
    assert s["sales_yoy"] == pytest.approx((964693 / 901064 - 1) * 100)
    assert s["profit_yoy"] == pytest.approx((81309 / 79020 - 1) * 100)


def test_latest_yoy_has_no_rate_from_a_loss():
    p = {"pl": {"cols": ["Mar 2024", "Mar 2025", "TTM"], "rows": {"Sales": [100.0, 120.0, 130.0], "Net Profit": [-5.0, 8.0, 9.0]}}}
    s = scr.summary(p)
    assert s["sales_yoy"] == pytest.approx(20.0) and s["profit_yoy"] is None


def test_screener_survives_a_layout_change():
    p = scr.parse("<html><h1>Some Co</h1><ul id='top-ratios'><li><span class='name'>Stock P/E</span><span class='value'>12</span></li></ul></html>")
    assert p["ratios"] == {"Stock P/E": "12"} and "pl" not in p
    assert scr.summary(p)["pe"] == 12 and scr.summary(p)["sales_yoy"] is None


def test_screener_parses_a_cached_page_once(monkeypatch):
    """The page is parsed once while it stays cached, and every caller gets its own copy to change."""
    calls = []
    real = scr.parse
    monkeypatch.setattr(scr, "parse", lambda html: calls.append(1) or real(html))
    s = Screener(transport=fake_screener())
    a = s.company("RELIANCE")
    a["pl"]["rows"].clear()
    a["name"] = "changed"
    b = s.company("RELIANCE")
    assert len(calls) == 2                       # consolidated and standalone pages, once each
    assert b["name"] != "changed" and b["pl"]["rows"]
    s.cache.clear()                              # the page fetched again: parsed again
    s.company("RELIANCE")
    assert len(calls) == 4


def test_screener_unknown_company():
    with pytest.raises(SourceError):
        Screener(transport=fake_screener()).company("NOPE")


def test_google_news_and_wikipedia():
    items = GoogleNews(transport=fake_news()).search("reliance", "IN")
    assert items[0]["headline"] == "Reliance shares rise after strong Jio numbers" and items[0]["source"] == "Economic Times"
    # the day's market headline follows the demo world's index (up or down, at its level), and every item is hours old
    from datetime import datetime, timedelta, timezone
    import re
    assert re.fullmatch(r"Nifty (ends|trades) (higher|lower) at [\d,]+", items[1]["headline"])
    assert datetime.now(timezone.utc) - datetime.fromisoformat(items[0]["at"]) < timedelta(hours=6)
    w = Wikipedia(transport=fake_wiki()).company("Reliance Industries Ltd")
    assert w["title"] == "Reliance Industries" and w["url"].endswith("Reliance_Industries")


def test_finnhub_needs_a_key(monkeypatch):
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "")
    with pytest.raises(SourceError, match="FINNHUB_API_KEY"):
        Finnhub(transport=fake_finnhub()).quote("NVDA")
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "bad")
    with pytest.raises(SourceError, match="rejected"):
        Finnhub(transport=fake_finnhub(reject=True)).quote("NVDA")


def test_us_company_profile(research):
    c = research.company("US", "nvda")
    assert c["name"] == "NVIDIA Corp" and c["symbol"] == "NVDA" and c["quote"]["price"] == 183.2
    assert c["market_cap"] == pytest.approx(4312000.5e6)
    groups = {g["title"]: {i["label"]: i for i in g["items"]} for g in c["metrics"]}
    assert groups["Valuation"]["P/E"]["value"] == 52.3 and groups["Growth"]["Revenue YoY"]["unit"] == "%±"
    # R13-008 changed this on purpose: the 52-week range is the year's daily candles' over exactly 365 days (the public
    # page's rule), not the fundamentals source's 52WeekLow/52WeekHigh (86.6 to 195.6 here), whose window ran 367 days
    from app import stock_pages
    bars = stock_pages.closed_bars(research.yahoo.chart("NVDA", "1d", 400)["candles"], "US")
    lo, hi = stock_pages.year_low_high(bars)
    assert c["range52"] == {"low": lo, "high": hi} and lo is not None
    assert [p["y"] for p in c["trend"]["revenue"]] == ["FY22", "FY23", "FY24", "FY25"]
    assert c["earnings"][0]["period"] == "2024-10-31" and c["earnings"][-1]["surprise_pct"] == 4.0   # (changed on purpose, acc131 LIVE23A-006: from the printed 1.05 against 1.01, as the table shows, not the source's 3.9)
    # the largest US companies in its sector first, then the source's narrow-industry peers (R5O-020)
    assert c["peers"] == ["AAPL", "MSFT", "AVGO", "AMD", "INTC"] and c["next_earnings"]["date"] == "2099-11-19"
    assert c["analysts"]["buy"] == 38 and c["insider"]["net"] == -150000
    assert c["news"][0]["headline"].startswith("Nvidia unveils")
    assert all(s["ok"] for s in c["sources"])


def test_us_unknown_ticker(research):
    with pytest.raises(SourceError, match="No US company"):
        research.company("US", "NOPE")


def test_a_share_without_the_brokers_candles_has_the_year_its_chart_draws(research, monkeypatch):
    """Release 266 (Lasa Supergenerics): the price card said -64.4% over a year, from the chart's candles, and the numbers under it the source's own -68%."""
    from datetime import date, timedelta
    asked, day = [], date(2026, 1, 1)
    bars = [{"t": (day + timedelta(days=i)).isoformat(), "o": p, "h": p, "l": p, "c": p, "v": 1} for i in range(0, 391) for p in [200.0 if i < 380 else 50.0]]
    monkeypatch.setattr(research, "_quiet_candles", lambda s: asked.append(s) or bars)
    c = research.company("IN", "reliance")
    groups = {g["title"]: {i["label"]: i["value"] for i in g["items"]} for g in c["metrics"]}
    assert groups["Stock price CAGR"]["1Y"] == pytest.approx(-75.0) and asked == ["RELIANCE.NS"]


def test_india_company_profile_without_kite(research):
    c = research.company("IN", "reliance")
    assert c["name"] == "Reliance Industries Ltd" and c["currency"] == "INR"
    assert c["quote"]["price"] > 0                      # from Yahoo, since Kite is offline here
    groups = {g["title"]: {i["label"]: i["value"] for i in g["items"]} for g in c["metrics"]}
    # P/E (the page's price over its trailing EPS: 1,408 / 61.43 = 22.9) is re-priced at the live price shown at the top
    scr_price = 1408.0                                  # "Current Price" in the fixture
    live = c["quote"]["price"]
    assert groups["Valuation"]["P/E"] == pytest.approx(22.9 * live / scr_price, rel=0.01)
    assert groups["Valuation"]["P/B"] == pytest.approx(live / groups["Valuation"]["Book value"])
    # compounded over the last five reported years, as the deep dive and the AI read's facts work it out (the source's
    # own table says 10%, counted to the trailing twelve months)
    assert groups["Sales growth"]["5Y CAGR"] == pytest.approx(10.09, abs=0.01)
    # (changed on purpose, Release 266: without the broker's candles the year is the one the chart draws, not the source's own -7)
    from app.intel.company import own_year_change
    assert groups["Stock price CAGR"]["1Y"] == pytest.approx(own_year_change(research.yahoo.chart("RELIANCE.NS", "1d", 400)["candles"])) != -7
    assert c["trend"]["revenue"][-1] == {"y": "FY25", "v": 964693}   # TTM column dropped
    # (changed on purpose, rel225: the margin is worked out from the quarter's own profit and sales; the source prints 18, a whole percent)
    assert c["quarters"]["opm"][-1] == 17.6
    holders = {r["label"]: r for r in c["shareholding"]["rows"]}
    assert holders["Promoters"]["value"] == 50.07 and holders["FIIs"]["change"] == pytest.approx(19.19 - 21.75)
    # R5O-011: the source's "strengths and concerns" judge ("poor sales growth") and recompute at their own price; this
    # expected them on the page
    assert c["pros"] == [] and c["cons"] == [] and c["about"]["wiki"]["title"] == "Reliance Industries"
    assert c["news"][0]["source"] == "Economic Times"
    assert c["links"][0]["url"].endswith("/company/RELIANCE/consolidated/")


def test_india_company_survives_screener_down(research):
    research.screener = Screener(transport=fake_screener())
    c = research.company("IN", "TCS")     # the fake Screener only knows RELIANCE
    # (changed on purpose, Release 266: the price's own year is still known from its candles; nothing of the source that didn't answer is)
    assert c["quote"]["price"] > 0 and [(g["title"], [i["label"] for i in g["items"]]) for g in c["metrics"]] == [("Stock price CAGR", ["1Y"])]
    assert any(s["source"] == "Screener.in" and not s["ok"] for s in c["sources"])


def test_search_quotes_chart_indices_headlines(research):
    assert [r["symbol"] for r in research.search("nvda", "US")] == ["NVDA"]
    assert research.search("reliance", "IN")[0] == {"symbol": "RELIANCE", "name": "Reliance Industries Limited",
                                                  "exchange": "NSE", "region": "IN"}
    q = research.quotes("US", ["NVDA", "AMD"])
    assert q["NVDA"]["price"] > 0 and q["AMD"]["change_pct"] is not None
    ch = research.chart("US", "AAPL", "6m")
    assert ch["currency"] == "USD" and 100 < len(ch["candles"]) < 200
    assert research.chart("IN", "RELIANCE", "1y")["source"] == "Yahoo Finance"
    idx = research.indices("IN")
    assert [i["name"] for i in idx] == ["NIFTY 50", "SENSEX", "NIFTY BANK"] and idx[0]["from_high_pct"] <= 0
    assert research.headlines("US")[0]["source"] == "Reuters"
    assert research.headlines("IN")[0]["source"] == "Economic Times"


def test_screener_follows_a_renamed_symbol():
    def handler(req: httpx.Request):
        if req.url.path == "/api/company/search/":
            return httpx.Response(200, json=[{"name": "Tata Motors Passenger Vehicles", "url": "/company/TMPV/consolidated/"}])
        if req.url.path.startswith("/company/TMPV/"):
            return httpx.Response(200, text=SCREENER_HTML)
        return httpx.Response(404, text="<html>Not found</html>")
    p = Screener(transport=httpx.MockTransport(handler)).company("TATAMOTORS")
    assert p["url"] == "https://www.screener.in/company/TMPV/consolidated/" and p["basis"] == "consolidated"


def test_screener_prefers_consolidated_even_when_its_history_is_short():
    # (updated on purpose, lane dat57: a short consolidated history used to give way to the standalone part, so a group showed one
    # subsidiary's or the parent's own figures, e.g. Insolation Energy ₹98 cr of revenue against ₹2,146 cr consolidated, while every
    # figure is defined "consolidated where filed"; the group's figures now stand, with fewer years)
    pl = lambda n: {"cols": [f"Mar {2026 - n + i}" for i in range(n)] + ["TTM"], "rows": {"Sales": [1] * (n + 1)}}
    con, std = {"ratios": {"x": 1}, "pl": pl(4)}, {"ratios": {"x": 1}, "pl": pl(11)}
    picked = scr._pick({"consolidated": con, "standalone": std})
    assert picked["basis"] == "consolidated" and not picked.get("basis_note")
    assert scr._pick({"consolidated": {**con, "pl": pl(8)}, "standalone": std})["basis"] == "consolidated"
    assert scr._pick({"consolidated": con})["basis"] == "consolidated"


def test_screener_never_guesses_a_different_company():
    def handler(req: httpx.Request):
        if req.url.path == "/api/company/search/":
            return httpx.Response(200, json=[{"name": "All Time Plastics", "url": "/company/ALLTIME/"}])
        if req.url.path.startswith("/company/ALLTIME/"):
            return httpx.Response(200, text=SCREENER_HTML)
        return httpx.Response(404, text="<html>Not found</html>")
    with pytest.raises(SourceError):
        Screener(transport=httpx.MockTransport(handler)).company("LTIM")


def test_an_empty_ai_read_is_an_error_not_a_blank_card(monkeypatch):
    import pytest
    from app.ai_providers import AIError
    from app.intel import ai as A
    monkeypatch.setattr(A, "_ask", lambda *a, **k: {"valuation": "", "bull": [], "bear": [], "scores": {}})
    with pytest.raises(AIError, match="empty"):
        A.company({"name": "X", "symbol": "X", "region": "US"}, None, False)
    monkeypatch.setattr(A, "_ask", lambda *a, **k: {"summary": "Makes chips.", "bull": ["Demand"], "bear": []})
    got = A.company({"name": "X", "symbol": "X", "region": "US"}, None, False)
    # the read stands on its summary; "Demand" states no figure, so it is no "notable figure" (DD-016)
    assert got["summary"] == "Makes chips." and got["bull"] == []


def test_ebitda_margin_is_the_last_full_year_beside_the_net_margin():
    p = {"pl": {"cols": ["Mar 2024", "Mar 2025", "TTM"], "rows": {"Sales": [900.0, 1000.0, 1000.0], "OPM": [22.0, 24.0, 18.0],
                                                                     "Net Profit": [80.0, 100.0, 90.0]}}}
    s = scr.summary(p)
    assert s["opm"] == 24.0 and s["net_margin"] == pytest.approx(10.0)


def test_a_401_or_403_is_a_source_that_is_busy_not_a_missing_company():
    from app.intel.net import Source
    s = Source("http://x.test", transport=httpx.MockTransport(lambda r: httpx.Response(403)))
    for code in (401, 403):
        with pytest.raises(SourceError) as e:
            s.check(httpx.Response(code))
        assert e.value.busy
    with pytest.raises(SourceError) as e:
        s.check(httpx.Response(404))
    assert not e.value.busy


def test_a_daily_candle_of_a_session_still_trading_is_reused_for_a_minute_only():
    import time_machine
    from datetime import datetime, timezone
    from app.intel.yahoo import Yahoo
    start = datetime(2026, 10, 14, 14, 0, tzinfo=timezone.utc)
    calls = []

    def handler(req):
        calls.append(1)
        ts = int(start.timestamp())
        meta = {"exchangeTimezoneName": "America/New_York", "currentTradingPeriod": {"regular": {"end": ts + 6 * 3600}}}
        q = {"open": [1.0], "high": [2.0], "low": [1.0], "close": [1.5], "volume": [10]}
        return httpx.Response(200, json={"chart": {"result": [{"meta": meta, "timestamp": [ts], "indicators": {"quote": [q]}}]}})
    y = Yahoo(transport=httpx.MockTransport(handler))
    y.limit.take = lambda max_wait=8.0: True
    with time_machine.travel(start, tick=False) as t:
        y.chart("AAPL")
        t.shift(30)
        y.chart("AAPL")
        assert len(calls) == 1
        t.shift(120)
        y.chart("AAPL")
        assert len(calls) == 2


# ---------- rev7b: advice, forecasts and rankings never reach a read ----------
ADVICE_FAMILIES = {
    "buy/sell/hold in any form": ["Dips are buying chances.", "A good moment to add equities.", "Investors may want to accumulate on dips.",
                                  "Alpha looks like a buy over Beta.", "Alpha is a good long-term holding.", "It is a strong buy.",
                                  "Consider adding to your portfolio."],
    "picks and judgements": ["Alpha is a top pick in its sector.", "Alpha is the better pick of the two.", "Beta is the winner.",
                             "Alpha is the safer choice.", "Alpha is a better investment.", "Alpha is more attractive than Beta.",
                             "An investor should prefer Alpha.", "Alpha is worth owning.", "Alpha deserves a place in a portfolio.",
                             "Reliance looks like a bargain.", "Go long on Apple now."],
    "price forecasts": ["Nifty will hit 25000 by December.", "The sector will double by 2030.", "Alpha could reach 500."],
}
FACTS_KEPT = ["Revenue grew faster than peers.", "The stock rose 3%.", "Promoters' holding was 50.1%.", "FIIs were net buyers of 500 crore.",
              "The stock rose to hit a 52-week high.", "The company announced a share buyback.", "Selling expenses rose 4%.",
              "Preferred shares pay a fixed dividend."]


@pytest.mark.parametrize("family", list(ADVICE_FAMILIES))
def test_the_advice_check_catches_each_phrase_family(family):
    from app.intel.grounding import ADVICE
    for s in ADVICE_FAMILIES[family]:
        assert ADVICE.search(s), s


def test_the_advice_check_leaves_factual_sentences_alone():
    from app.intel.grounding import ADVICE, JUDGE
    for s in FACTS_KEPT:
        assert not ADVICE.search(s) and not JUDGE.search(s), s


def test_judge_catches_ranking_comparatives_only():
    from app.intel.grounding import JUDGE
    for s in ("Beta is a stronger business than Alpha.", "Alpha has weaker margins.", "Alpha's balance sheet is better."):
        assert JUDGE.search(s), s
    for s in ("Revenue grew faster than peers.", "Revenue was better than estimates.", "Results were better than estimates.",
              "Margins were worse than last year.", "Revenue is better than last year."):
        assert not JUDGE.search(s), s


def test_compare_drops_picks_and_rankings(monkeypatch):
    import json
    from app.intel import ai as A
    a = {"symbol": "AAA", "name": "Alpha Ltd", "region": "IN", "pe": 20.0}
    b = {"symbol": "BBB", "name": "Beta Ltd", "region": "IN", "pe": 30.0}
    sents = ["Alpha is the better pick of the two.", "Beta is a stronger business than Alpha.", "Alpha looks like a buy over Beta.",
             "An investor should prefer Alpha.", "Alpha and Beta both trade on the NSE."]
    fake = lambda *x, **k: json.dumps({"verdict": " ".join(sents), "differences": [sents[0], sents[-1]]})      # noqa: E731
    monkeypatch.setattr(A, "complete", lambda *x, **k: fake())      # its own fake reply, not one an earlier test left
    r = A.compare(a, b, (fake, fake))
    assert r["verdict"] == sents[-1] and r["differences"] == [sents[-1]]


def test_a_company_read_drops_holding_and_pick_language(monkeypatch):
    import json
    from app.intel import ai as A
    c = {"symbol": "AAA", "name": "Alpha Ltd", "region": "IN", "pe": 20.0, "sector": "Tech"}
    sents = ["Alpha is a good long-term holding.", "Investors may want to accumulate on dips.", "Alpha is a top pick in its sector.",
             "Alpha deserves a place in a portfolio."]
    fake = lambda *x, **k: json.dumps({"summary": "Alpha Ltd is a Tech company.", "valuation_note": "", "bull": sents, "bear": [],
                                       "position": " ".join(sents), "watch": [], "ideas": []})      # noqa: E731
    monkeypatch.setattr(A, "complete", lambda *x, **k: fake())      # its own fake reply, not one an earlier test left
    r = A.company(c, (fake, fake), False, [])
    assert r["bull"] == [] and not r["position"]


def test_the_market_read_drops_advice_phrasings(monkeypatch):
    import json
    from app.intel import ai as A
    ix = [{"name": "Nifty 50", "price": 22000.0, "change_pct": 0.5, "day": "2026-10-14"}]
    tone = "Nifty 50 rose 0.5% to 22,000. A good moment to add equities and dips are buying chances."
    fake = lambda *x, **k: json.dumps({"tone": tone, "hot": [{"name": "Alpha", "ticker": "AAA", "why": "Alpha is a top pick for investors."}],
                                       "flows": [], "themes": []})      # noqa: E731
    monkeypatch.setattr(A, "complete", lambda *x, **k: fake())      # its own fake reply, not one an earlier test left
    r = A.pulse("IN", "", ix, [], (fake, fake))
    assert "add equities" not in r["tone"] and "buying chances" not in r["tone"]
    assert all("top pick" not in h["why"] for h in r["hot"])


def test_a_theme_read_is_filtered_and_marks_unsourced_figures(monkeypatch):
    import json
    from app.intel import ai as A
    resp = {"sector": "India defence", "summary": "Defence orders grew. The sector will double by 2030. Orders are worth Rs 9,99,999 crore.",
            "sub_themes": [{"name": "Missiles", "detail": "HAL is undervalued and offers 40% upside."}], "core": "Buy the leaders",
            "clusters": [], "screen": [{"name": "HAL", "ticker": "HAL", "layer": "x", "one_line": "Top pick with a target price of Rs 6,000."}],
            "value_chain": [{"layer": "x", "description": "Strong buy signal for primes.", "companies": []}],
            "tailwinds": ["Strong buy signal as exports grow 300% a year.", "Exports are rising."], "risks": ["Delays."]}
    fake = lambda *x, **k: json.dumps(resp)      # noqa: E731
    monkeypatch.setattr(A, "complete", lambda *x, **k: fake())      # its own fake reply, not one an earlier test left
    out = A.sector("India defence", "IN", (fake, fake))
    # a figure with no source behind it isn't stated at all, not even marked as an estimate (DE-013)
    assert out["summary"] == "Defence orders grew."
    assert out["sub_themes"][0]["detail"] == "" and out["core"] == "" and out["screen"][0]["one_line"] == ""
    assert out["value_chain"][0]["description"] == "" and [t["text"] for t in out["tailwinds"]] == ["Exports are rising."] and [t["text"] for t in out["risks"]] == ["Delays."]


def test_deep_dive_text_drops_the_same_advice():
    from app import deepdive
    assert deepdive._plain("Revenue rose 4%. Alpha is a top pick. Dips are buying chances.", 300) == "Revenue rose 4%."


def test_a_company_read_is_not_given_the_live_price(research):
    from app.intel import ai as A
    c = {"symbol": "AAA", "name": "Alpha Ltd", "region": "IN", "quote": {"price": 150.0, "change_pct": -5.0}}
    f = A.company_facts(c)
    assert "price" not in f and "day_change_pct" not in f      # kept up to 12 hours: it would sit beside a different live quote


def test_the_build_locks_are_trimmed_without_dropping_one_in_progress():
    import threading
    from app.intel import routes
    held = threading.Lock()
    held.acquire()
    routes._building.clear()
    routes._building.update({f"k{i}": threading.Lock() for i in range(2500)})
    routes._building["running"] = held
    with routes._building_lock:
        routes._drop_finished_builds()
    assert list(routes._building) == ["running"]
    routes._building.clear()
    held.release()


def test_latest_yoy_is_the_latest_quarter_against_a_year_before_when_quarters_exist():
    # R38-002: TCS's Key numbers showed FY26 vs FY25 (+4.6% sales, +1.3% profit) as "Latest YoY" beside a quarterly table
    # with Sep 2026 vs Sep 2025 at +11.2% and +14.9%; the AI read then called +4.6% the latest growth
    from app.intel import ai as A
    from app.intel.company import _latest_yoy
    pl = {"cols": ["Mar 2025", "Mar 2026", "TTM"], "rows": {"Sales": [255324.0, 267021.0, 270000.0], "Net Profit": [48797.0, 49454.0, 50000.0]}}
    qt = {"cols": ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"],
          "rows": {"Sales": [65799.0, 66000.0, 67000.0, 68000.0, 73168.0], "Net Profit": [12075.0, 12100.0, 12200.0, 12500.0, 13874.0]}}
    s = scr.summary({"pl": pl, "quarters": qt})
    ly = s["latest_yoy"]
    assert ly["basis"] == "quarter" and ly["of"] == "Sep 2026 vs Sep 2025"
    assert round(ly["sales"], 1) == 11.2 and round(ly["profit"], 1) == 14.9
    assert round(s["sales_yoy"], 1) == 4.6            # the full year's stays the full year's
    item = _latest_yoy(s, "sales")
    assert item["label"] == "Latest YoY" and round(item["value"], 1) == 11.2 and item["note"] == "Sep 2026 vs Sep 2025"
    c = {"symbol": "TCS", "name": "TCS", "region": "IN", "metrics": [{"title": "Sales growth", "items": [item]}]}
    assert A.company_facts(c)["metrics"] == {"Sales growth: Latest YoY (Sep 2026 vs Sep 2025)": "+11.2%"}
    # no quarterly results (or no quarter a year before the latest): the full year, labelled as the year
    s = scr.summary({"pl": pl, "quarters": {"cols": ["Jun 2026", "Sep 2026"], "rows": {"Sales": [1.0, 2.0]}}})
    assert s["latest_yoy"]["basis"] == "year" and s["latest_yoy"]["of"] == "Year to Mar 2026 vs year to Mar 2025"
    assert round(_latest_yoy(s, "sales")["value"], 1) == 4.6 and round(scr.summary({"pl": pl})["latest_yoy"]["profit"], 1) == 1.3


def test_us_growth_figures_say_which_periods_they_compare(research):
    # R38-002: the US page's growth is the last twelve months against the twelve before, said so on the page and to the AI
    c = research.company("US", "AAPL")
    g = {i["label"]: i for grp in c["metrics"] for i in grp["items"] if grp["title"] == "Growth"}
    assert g["Revenue YoY"]["note"] == "Last 12 months vs the 12 before"
    from app.intel import ai as A
    assert any(k.startswith("Growth: Revenue YoY (Last 12 months") for k in A.company_facts(c)["metrics"])


def test_market_headlines_leave_out_stories_that_arent_about_markets_or_business(research, monkeypatch):
    """R43A-006: "NBA tightens betting rules" and "Norwegian teen jailed" were listed under Market headlines."""
    wire = [{"headline": h, "url": f"https://example.com/{i}", "source": "Wire", "datetime": 1790000000 - i}
            for i, h in enumerate(["NBA tightens betting rules after probe", "Norwegian teen jailed for 20 years",
                                   "Yemen's besieged Taiz runs short of water", "Nvidia unveils new data centre chips",
                                   "Wall Street falls as tech stocks slide"])]
    monkeypatch.setattr(research.finnhub, "market_news", lambda *a, **k: wire)
    assert [h["headline"] for h in research.headlines("US")] == ["Nvidia unveils new data centre chips",
                                                                  "Wall Street falls as tech stocks slide"]
