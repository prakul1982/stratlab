"""Release 236 (the scoring round, 25 Dec 2026): one figure and one wording on every page. A kept AI read shows the page's figures and results date
of now; nobody else's words are reworded; a stored page is built again when the way a figure is worked out changes."""
from datetime import date

import pytest

from app import money_calendar, screens, stock_pages
from app.branding import public_research, public_text
from app.formula_screen import FUNDAMENTALS as FORMULA
from app.intel import ai as A
from app.intel import routes
from app.intel.screener import ROE_WORDS

DAY = date(2026, 12, 25)


@pytest.mark.parametrize("name", ["Gemini Edibles and Fats India Ltd", "Yahoo Japan Corp", "Zerodha Broking Ltd", "Kite Realty Group Trust",
                                  "Google Cloud and Gemini drive a record quarter", "Mistral wins a contract with Gemini"])
def test_a_providers_word_inside_someone_elses_name_or_headline_stays(name):
    assert public_text(name) == name
    assert public_research({"news": [{"headline": name, "source": "Reuters"}]})["news"][0]["headline"] == name


def test_our_own_messages_still_name_no_provider():
    for msg in ("Mistral OCR: 429", "Gemini: the PDF is too large to send", "(Mistral OCR: 429; Gemini: 503)", "Gemini is busy", "Zerodha cancelled today's Kite token",
                "Yahoo has no prices for XYZ.", "Couldn't reach Yahoo Finance (ConnectError).", "Kite Connect refused", "Screener.in has no page for ABC."):
        out = public_text(msg)
        assert not any(n in out for n in ("Mistral", "Gemini", "Zerodha", "Kite", "Yahoo", "Screener")), out


def test_a_filings_words_are_shown_as_filed():
    rows = [{"at": "2026-12-01", "title": "Press release: Google brings Gemini to Zerodha and Kite users", "text": "", "url": "https://x.y/a"}]
    got = stock_pages.listed_filings(rows)
    assert got[0]["name"] == "Press release: Google brings Gemini to Zerodha and Kite users"


def test_a_persons_own_calendar_note_is_not_reworded():
    import inspect
    assert "public_text(e['title'])" not in inspect.getsource(money_calendar)


READ = {"summary": "It sells software.", "bull": ["Return on equity is 51.8% and ROCE is 63.0%."], "bear": [], "watch": ["The date of the next quarterly results is not announced yet."],
        "facts": [{"id": "growth", "label": "Growth", "items": [{"label": "Sales, 3 years", "text": "5.8% a year"}]},
                  {"id": "margins", "label": "Margins and returns", "items": [{"label": "ROE", "text": "51.8%"}]}]}


def test_a_kept_reads_figure_rows_are_the_pages_of_now():
    out = A.with_rows_now(READ, [{"id": "margins", "label": "Margins and returns", "items": [{"label": "ROE", "text": "48.7%"}]}])
    assert [r["id"] for r in out["facts"]] == ["growth", "margins"]
    assert out["facts"][1]["items"][0]["text"] == "48.7%"
    # a page that shows none leaves none beside the read
    gone = A.with_rows_now(READ, [{"id": "growth", "label": "Growth", "items": [{"label": "Sales, 3 years", "text": "6% a year"}]}])
    assert [r["id"] for r in gone["facts"]] == ["growth"]


@pytest.mark.parametrize("line", ["The date of the next quarterly results is not announced yet.", "The next results date isn't known.", "No date is set for the next earnings.",
                                  "The next quarterly results are due on Sat, 9 Jan."])
def test_a_known_results_date_replaces_a_line_that_says_none_or_another(line):
    cal = {"next": {"date": "2027-01-12"}}
    out = A.dated_watch({**READ, "watch": [line, "The annual meeting is on Fri, 5 Mar."]}, cal, DAY)
    assert out["watch"] == ["The next quarterly results are due on Tue, 12 Jan 2027.", "The annual meeting is on Fri, 5 Mar."]
    assert A.dated_watch({**READ, "watch": [line]}, {"next": None}, DAY)["watch"] == [line]
    right = {**READ, "watch": ["The next results are due on Tue, 12 Jan 2027."]}
    assert A.dated_watch(right, cal, DAY) == right


@pytest.mark.parametrize("region,symbol", [("IN", "TCS"), ("US", "AAPL")])
def test_every_kept_read_is_served_through_the_one_place(monkeypatch, region, symbol):
    from app import results
    rows = [{"id": "margins", "label": "Margins and returns", "items": [{"label": "ROE", "text": "48.7%"}]}]
    monkeypatch.setattr(results, "lookup", lambda r, s: {"next": {"date": "2099-01-12"}, "last": None})
    monkeypatch.setattr(routes, "page_now", lambda r, s: {"region": r, "symbol": s, "name": s, "metrics": [
        {"title": "Returns and quality", "items": [{"label": "ROE", "value": 48.7, "unit": "%"}]}]})
    monkeypatch.setattr(routes, "company_key_facts", lambda r, c: rows)

    class Hub:
        def chart(self, *a, **k):
            return {"candles": []}
    monkeypatch.setattr(routes, "hub", Hub())
    out = routes.read_now(READ, region, symbol)
    assert out["facts"][-1]["items"][0]["text"] == "48.7%"
    assert not any("51.8" in x for x in out["bull"])            # a sentence whose figure the page no longer shows is left out
    assert "2099" in out["watch"][0]
    import inspect
    src = inspect.getsource(routes.company_ai)
    assert src.count("read_now(") == 2 and "with_live_price" not in src


def test_return_on_equity_is_explained_one_way():
    assert screens.RANGES["roe"][2] == ROE_WORDS and ROE_WORDS in FORMULA["roe"][2]
    assert "average" in ROE_WORDS


def test_pages_stored_before_the_one_return_on_equity_are_built_again():
    assert stock_pages.FACTS_VERSION >= 12


# ---------- a server's settings are never a customer's message ----------
def test_no_customer_message_names_a_server_key():
    from app.branding import public_text
    for m in ("Finnhub rejected FINNHUB_API_KEY, or this data needs a paid plan.", "US company data needs FINNHUB_API_KEY on the server (free at finnhub.io).",
              "Couldn't read the filing: SOME_NEW_TOKEN is missing."):
        got = public_text(m)
        assert got == "This part isn't available right now.", got
    assert public_text("The results are late. OTHER_API_KEY isn't set.") == "This part isn't available right now. The results are late."
    assert public_text("RELIANCE_IND is a ticker") == "RELIANCE_IND is a ticker"


# ---------- one rule for the change over a year, and the public page's peers ----------
def _closes(start, n, c0, step):
    from datetime import date, timedelta
    d = date.fromisoformat(start)
    return [{"t": (d + timedelta(days=i)).isoformat(), "c": c0 + step * i, "v": 100} for i in range(n) if (d + timedelta(days=i)).weekday() < 5]


def test_the_year_starts_from_the_last_close_on_or_before_the_same_date_in_the_app_and_on_the_public_chart():
    import json
    import shutil
    import subprocess
    from app import stock_pages
    from app.intel.company import own_year_change
    bars = _closes("2025-11-20", 400, 100.0, 0.25)           # ends Fri 24 Dec 2026's week; a year earlier falls on a weekend for some ends
    node = shutil.which("node")
    for cut in range(len(bars) - 8, len(bars)):
        some = bars[:cut]
        mine = own_year_change(some)
        assert mine is not None
        if not node:
            continue
        series = stock_pages.chart_series(some)
        js = stock_pages.CHART_JS
        src = js[js.index("var RANGES"):js.index(";", js.index("var RANGES")) + 1] + js[js.index("function slice(r)"):js.index("function", js.index("function slice(r)") + 9)]
        out = subprocess.run([node, "-e", f"var data={json.dumps(series)};if(!data.t[0]||typeof data.t[0]==='string')data.t=data.t.map(x=>Date.parse(x)/864e5);{src};var s=slice('1y');console.log((s.c[s.c.length-1]/s.c[0]-1)*100)"],
                             capture_output=True, text=True, timeout=30)
        assert abs(float(out.stdout) - mine) < 0.02, (out.stdout, out.stderr[-300:], mine)


def test_a_us_page_gives_its_own_closes_change_over_the_year():
    import inspect
    from app.intel import company
    src = inspect.getsource(company)
    assert '_item("1Y return", year if year is not None else' in src and src.count("own_year_change(") >= 3


def test_a_peer_in_the_table_is_not_a_button_under_it(monkeypatch):
    from app import stock_pages
    rows = [{"symbol": "AAA", "market_cap": 50000.0, "pe": 20.0, "price": 100.0}, {"symbol": "BBB", "market_cap": 30000.0, "pe": 12.5, "price": 50.0}]
    monkeypatch.setattr(stock_pages, "_sized", lambda region: rows)
    monkeypatch.setattr(stock_pages, "_row_cap", lambda region, r: r["market_cap"])
    f = {"region": "IN", "name": "Me", "market_cap": 40000.0, "pe": 18.0, "market_cap_unit": "₹ crore"}
    sec = {"title": "Same industry", "caption": "The largest, by market value.", "rows": [("AAA", "Aaa Ltd"), ("BBB", "Bbb Ltd"), ("CCC", "Ccc Ltd")]}
    assert "Aaa Ltd" in stock_pages._peer_table(f, "IN", "ME", sec) and sec["in_table"] == {"AAA", "BBB"}
    assert stock_pages._links("IN", []) == ""


def test_public_pages_lead_to_the_words():
    from app import stock_pages
    assert "/help#words" in stock_pages._how({"region": "IN"}) and "/help#words" in stock_pages._how({"region": "US"})


def test_the_theme_page_is_sent_only_what_it_reads_and_the_kept_theme_is_unchanged():
    from app.intel import theme_routes as T
    row = {"symbol": "ABC", "revenue": 1.0, "calc": {"in": True, "why": ""}, **{k: {"x": 1} for k in T.WEB_UNREAD}}
    dive = {"sector": "Defence", "layers": [{"layer": "Missiles", "companies": [row], "history": {"years": ["FY25"]}}, {"layer": "None yet"}]}
    out = T.for_page(dive)
    assert out["layers"][0]["companies"] == [{"symbol": "ABC", "revenue": 1.0, "calc": {"in": True, "why": ""}}]
    assert out["layers"][0]["history"] == {"years": ["FY25"]} and out["layers"][1] == {"layer": "None yet"} and out["sector"] == "Defence"
    assert set(row) >= T.WEB_UNREAD, "the decks and the workbook still have every field"
    assert T.for_page({"preparing": True}) == {"preparing": True}


def test_a_missing_server_setting_is_named_to_the_owner_alone():
    from app.branding import for_the_owner, public_text
    said = "Set RESEND_API_KEY in the server's settings. Then try again."
    assert public_text(said) == "This part isn't available right now. Then try again."
    assert public_text(said, owner=for_the_owner("/admin/alerts/test")) == said and for_the_owner("/billing/webhook")
    assert not any(for_the_owner(p) for p in ("/research/company/US/AAPL", "/administer", "/billing/verify", "/me"))


def test_an_error_naming_a_setting_reaches_a_customer_without_it():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.responses import err

    @app.get("/_r236/{path}")
    def boom(path: str):
        err(503, "off", "Set EXAMPLE_API_KEY on the server first.")
    try:
        r = TestClient(app).get("/_r236/x")
        assert r.status_code == 503 and r.json()["detail"] == {"code": "off", "message": "This part isn't available right now."}
    finally:
        app.router.routes[:] = [x for x in app.router.routes if getattr(x, "path", "") != "/_r236/{path}"]


def test_a_theme_nothing_moved_in_is_answered_from_the_answer_kept(monkeypatch):
    import json as J
    import time as clock

    from fastapi.responses import JSONResponse

    from app.intel import theme_routes as T
    from app.theme_engine import plan_gate, serve, served
    m = {"_library": "Defence", "sector": "Defence", "generated_at": 1, "value_chain": []}
    built, at, close = [], [("a1", None)], ["2026-12-24"]

    class R:
        theme_map = staticmethod(lambda profile, region, q: ("IN", "Defence", m, None))
        index_rows = staticmethod(lambda r: [{"symbol": "HAL", "price_at": close[0]}])
        ok = staticmethod(lambda x: JSONResponse(x))

    def page(r, theme, m_, profile, refresh=False, by=None):
        built.append(1)
        T._looked[("IN", "defence")] = clock.time()
        return {"as_of": "2026-12-24", "n": len(built), "layers": [{"layer": "L", "companies": [{"symbol": "HAL", "years": [1]}]}]}

    monkeypatch.setattr(T, "_routes", lambda: R)
    monkeypatch.setattr(T, "BEHIND_ON", True)
    monkeypatch.setattr(T, "checked", lambda r, t, x: x)
    monkeypatch.setattr(T, "page_dive", page)
    monkeypatch.setattr(plan_gate, "allowed", lambda p: p == "pro")
    monkeypatch.setattr(serve, "served_mode", lambda r, t: "v2")
    monkeypatch.setattr(served, "stamp", lambda r, t: at[0])
    monkeypatch.setattr(T, "_looked", {})
    T._READY.clear()
    ask = lambda who="pro": J.loads(T.theme_dive("Defence", "IN", profile=who).body)      # noqa: E731
    first = ask()
    assert first["n"] == 1 and "years" not in first["layers"][0]["companies"][0]
    assert ask() == first and len(built) == 1                      # nothing moved: the same answer, nothing worked out
    assert ask("free")["n"] == 2 and ask()["n"] == 1               # another plan never gets this one's answer
    at[0] = ("a2", None)
    assert ask()["n"] == 3                                         # the kept page was written again
    # Release 266: a page that is behind is answered from what is kept, said to be updating, and looked at again behind the reader, who got the
    # whole way of it (7 to 10 s on a busy server, 1 Jan 2027) on every open while it waited
    monkeypatch.setattr(T, "LOOK_AGAIN", 60.0)

    def looked():
        for j in [j for k, j in list(T._jobs.items()) if k[0] == "theme-look"]:
            assert j["done"].wait(5) and j["state"] == "done"
        return len(built)
    close[0] = "2026-12-28"
    got = ask()
    assert (got["n"], got["updating"]) == (3, True) and looked() == 3      # (looked at less than a minute ago: not again)
    monkeypatch.setattr(T, "LOOK_AGAIN", -1.0)
    assert ask()["n"] == 3 and looked() == 4 and ask()["n"] == 4 and looked() == 5
    close[0] = "2026-12-24"
    assert "updating" not in ask() and looked() == 5                       # nothing is behind: no look
    T._looked[("IN", "defence")] = clock.time() - served.LOOK_EVERY - 5
    got = ask()
    assert got["n"] == 5 and "updating" not in got and looked() == 6       # not looked at lately: answered at once, looked at behind
    served._due.add(("IN", "defence"))
    try:
        assert ask()["updating"] is True and looked() == 7                 # something it reads was kept since
    finally:
        served._due.discard(("IN", "defence"))

    def gone(*a, **k):
        raise T.Preparing("being made")
    monkeypatch.setattr(T, "page_dive", gone)                              # it may not be shown any more: the next reader is told so
    T._looked[("IN", "defence")] = 0.0
    assert ask()["n"] == 7 and looked() == 7 and ask().get("preparing")
    for k in range(40):
        T._keep_ready(("IN", f"t{k}", True, 1), {"as_of": "2026-12-24"}, JSONResponse({"k": k}))
    assert len(T._READY) == T.READY_KEEP
    T._READY.clear()
