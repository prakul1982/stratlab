"""Release 241, picture 55: the Briefs page and the emailed brief are drawn from one list of parts, in one order, with the same words and figures."""
import html as H
import re
from datetime import date, datetime, timedelta

import pytest

from app import breadth, closes, email_previews, heatmap, market_events, screens
from app.newsletter import content, job, pdf, pictures, tables, write

THU = date(2026, 12, 24)


def words(part: dict) -> list[str]:
    """Every word and figure the page prints of a part, in its order (BriefParts.tsx)."""
    i, out = part["id"], []
    if i == "indices":
        return [x for c in part["cells"] for x in (c["name"], c["level"], c["text"], c.get("under")) if x]
    out = [part["title"], part.get("note")]
    for r in part.get("said") or []:
        out.append(r)
    for r in part.get("rows") or []:
        out += {"industries": lambda: [r["name"], r["text"]], "movers": lambda: [r["name"], r["move"], r["text"]], "stage2": lambda: [r["name"], r["price"], r["text"], r["said"]],
                "headlines": lambda: [r["when"], r["text"], r["source"]], "moved": lambda: [r["name"], r["price"], r["text"], r["since"], *[x["t"] for x in r["lines"]]],
                "paper": lambda: [r["name"], r["note"], r["text"]]}.get(i, lambda: [r["when"], r.get("name"), r["text"], r.get("at")])()
    return [x for x in out if x]


def shown(html: str) -> str:
    body = re.sub(r"<style.*?</style>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", " ", body)).replace("\xa0", " "))


def in_order(text: str, wanted: list[str]) -> str | None:
    at = 0
    for w in wanted:
        w = re.sub(r"\s+", " ", w)
        found = text.find(w, at)
        if found < 0:
            return w
        at = found
    return None


SAMPLES = [("IN", False), ("IN", True), ("US", False), ("US", True), ("mine", False)]


@pytest.fixture()
def built(monkeypatch):
    """The sample issue of each kind as the job would store it (no mail, no price source, no AI)."""
    monkeypatch.setattr(email_previews, "_stored_market", lambda *a: None)
    kept = []
    real = email_previews._issue
    monkeypatch.setattr(email_previews, "_issue", lambda facts: kept.append(real(facts)) or kept[-1])

    def make(which, weekly):
        email_previews._my_stocks() if which == "mine" else email_previews._market(which, weekly)
        return kept[-1]
    return make


@pytest.mark.parametrize("which,weekly", SAMPLES)
def test_the_page_and_the_email_say_the_same_words_and_figures_in_the_same_order(built, which, weekly):
    from app import main
    issue = built(which, weekly)
    parts = main.news_view(issue)["parts"]                                            # what the page draws
    assert [p["id"] for p in parts] == (["moved", "dates", "paper", "same"] if which == "mine" else
                                        ["indices", "breadth", "industries", "movers", "stage2", "headlines", "next"])
    everything = [w for p in parts for w in words(p)]
    assert len(everything) > 15
    assert in_order(shown(issue["html"]), everything) is None, "missing from the email, or out of order"
    # the plain-text version has every figure too: a part's own words, in the parts' order
    text = re.sub(r"\s+", " ", issue["text"])
    at = 0
    for p in parts:
        for w in words(p):
            assert re.sub(r"\s+", " ", w) in text[at:], (p["id"], w)
        if p["id"] != "indices":
            at = text.index(p["title"], at)


@pytest.mark.parametrize("which,weekly", SAMPLES)
def test_the_email_needs_no_script_and_no_blocked_image_and_isnt_clipped(built, which, weekly):
    html = built(which, weekly)["html"]
    assert "<script" not in html and "<svg" not in html and len(re.findall(r"<img", html)) <= 1       # the logo, as before
    assert len(html.encode()) < 100_000                                                                # a mail client cuts a longer one short
    assert "prefers-color-scheme:dark" in html


def test_every_table_the_picture_doesnt_show_whole_stays_in_the_email_and_no_table_is_printed_twice(built):
    issue = built("IN", False)
    body = shown(issue["html"])
    assert "The figures behind it" in body
    for t in tables.of(issue):
        if t["kind"] == "table" and t["title"] != "Headlines":
            assert body.find(t["title"], body.index("The figures behind it")) > 0, t["title"]
    assert body.count(issue["sections"][-1]["items"][0]["text"][:40]) == 1            # a headline once, in its picture


def test_the_pages_closed_rows_and_the_pdf_have_every_industry_and_the_movers(built):
    from app import main
    view = main.news_view(built("IN", False))
    by = {t["title"]: t for t in view["tables"]}
    assert by["Industries on the day"]["head"] == ["Industry", "Companies", "Change"] and len(by["Industries on the day"]["rows"]) == 6
    assert by["Who moved the market most"]["rows"][0][0]["t"] == "ITC" and by["Who moved the market most"]["rows"][0][2]["t"] == "−₹7,420 cr"
    assert pdf.build(built("IN", False))[:4] == b"%PDF"


def test_an_issue_from_before_the_pictures_draws_what_its_own_sections_give():
    old = {"id": "market.IN.2026-12-24", "kind": "market", "region": "IN", "day": "2026-12-24", "weekly": False, "subject": "Market Brief India",
           "summary": "x", "indices": [{"name": "NIFTY 50", "price": 25280.4, "change_pct": -0.96}],
           "sections": [{"title": "Market holiday", "items": [{"text": "The India market is closed on Fri 25 Dec (Christmas). The next session is Mon 28 Dec."}]}]}
    parts = pictures.of(old)
    assert [p["id"] for p in parts] == ["indices", "next"]
    assert parts[0]["cells"] == [{"name": "NIFTY 50", "level": "25,280.40", "v": -0.96, "text": "−0.96%", "tone": "down"}]     # no year held: no year drawn
    assert "at" not in parts[0]["cells"][0] and parts[1]["rows"] == []


# ---------- gathered when the issue is built ----------
def _world(monkeypatch, n=6, **view):
    tiles = [{"s": f"S{i}", "n": f"Company {i} Ltd", "sec": "Banks" if i < 5 else "Power", "px": 110.0 if i == 0 else 90.0 if i == 1 else 100.0,
              "r": [10.0 if i == 0 else -10.0 if i == 1 else 0.0]} for i in range(n)]
    monkeypatch.setattr(heatmap, "view", lambda region, universe=None, *a, **k: {"as_of": THU.isoformat(), "tiles": tiles, **view})
    monkeypatch.setattr(screens, "load_index", lambda region: {"rows": [{"symbol": t["s"], "market_cap": 1100.0 if t["s"] == "S0" else 900.0 if t["s"] == "S1" else 1000.0, "price": t["px"]} for t in tiles]})
    monkeypatch.setattr(breadth, "MIN_MEMBERS", 5)
    monkeypatch.setattr(breadth, "load_hist", lambda g: {"2026-12-23": [{"adv": 3, "dec": 2}.get(c) for c in breadth.COLS]})
    monkeypatch.setattr(content, "previous_trading_day", lambda region, d: d - timedelta(days=1))


def test_the_market_part_counts_weighs_and_ranks_by_hand(monkeypatch):
    _world(monkeypatch)
    m = pictures.market("IN", THU, False, THU - timedelta(days=1))
    assert (m["up"], m["down"], m["same"], m["of"]) == (1, 1, 4, 6) and m["before"] == {"up": 3, "down": 2}
    # each company was worth 1,000 before: S0 gained 100, S1 lost 100, so the five banks together are flat
    assert m["industries"] == [["Banks", 0.0, 5]]                                       # one power company isn't an industry's move
    assert m["movers"] == [["S1", "Company 1", -100.0, -10.0], ["S0", "Company 0", 100.0, 10.0]]


@pytest.mark.parametrize("view", [{"as_of": "2026-12-23"}, {"unsettled": True}, {"live": {"day": "2026-12-24", "close": False}}])
def test_an_older_days_figures_are_never_a_briefs(monkeypatch, view):
    _world(monkeypatch, **view)
    assert pictures.market("IN", THU, False, THU - timedelta(days=1)) is None


def test_the_days_ahead_are_after_the_brief_and_in_its_markets_time(monkeypatch):
    monkeypatch.setattr("app.data.calendar.is_trading_day", lambda m, d: d.weekday() < 5 and d != date(2026, 12, 25))
    evs = [{"date": "2026-12-24", "kind": "us", "title": "Today's", "time": "19:00"}, {"date": "2026-12-25", "kind": "holiday", "market": "US", "title": "Christmas"},
           {"date": "2026-12-30", "kind": "us", "title": "Pending home sales", "time": "20:30"}, {"date": "2026-12-29", "kind": "expiry", "title": "Monthly F&O expiry", "time": "15:30"}]
    monkeypatch.setattr(market_events, "events", lambda frm=None, to=None, **k: evs)
    assert pictures.ahead("US", THU) == [{"day": "2026-12-28", "text": "The next session"}, {"day": "2026-12-30", "text": "Pending home sales", "at": "10:00 ET"}]
    assert pictures.ahead("IN", THU) == [{"day": "2026-12-28", "text": "The next session"}, {"day": "2026-12-29", "text": "Monthly F&O expiry", "at": "15:30 IST"}]


@pytest.mark.parametrize("v,region,said", [(-31209.4, "IN", "−₹31,209 cr"), (123456, "IN", "+₹1.23 lakh cr"), (47700, "US", "+$47.7 bn"), (-1.25e6, "US", "−$1.25 tn"), (640, "US", "+$640 mn")])
def test_a_change_in_value_in_each_markets_words(v, region, said):
    assert pictures.value_words(v, region) == said


def test_sparks_end_at_the_briefs_own_price_and_keep_their_ends(monkeypatch):
    days = [((THU - timedelta(days=126 - i)).isoformat(), 100.0 + i) for i in range(126)]            # to the day before
    monkeypatch.setattr(closes, "series", lambda region, s, through, n: days)
    got = pictures.sparks("IN", THU, [{"symbol": "SBIN", "price": 1092.0}])["SBIN"]
    assert len(got) == pictures.SPARK_POINTS and got[0] == 100.0 and got[-1] == 1092.0
    monkeypatch.setattr(closes, "series", lambda region, s, through, n: days[-4:])
    assert pictures.sparks("IN", THU, [{"symbol": "SBIN", "price": 1092.0}]) == {}                   # five closes aren't a shape
    assert pictures.spark_heights([1, 2, 3], 3, 20) == [2, 11, 20]


def test_a_part_that_cant_be_read_is_left_out_and_the_brief_still_built(monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("no")
    monkeypatch.setattr(heatmap, "view", broken)
    monkeypatch.setattr(market_events, "events", broken)
    monkeypatch.setattr("app.data.calendar.is_trading_day", lambda m, d: d.weekday() < 5)
    monkeypatch.setattr(content, "index_year", broken)
    got = pictures.gather("IN", THU, False, {"indices": [{"name": "NIFTY 50"}], "scan": {}})
    assert set(got) == {"ahead"}
    monkeypatch.setattr(pictures, "of", broken)
    html, text = write.render({"id": "market.IN.2026-12-24", "kind": "market", "region": "IN", "day": "2026-12-24", "subject": "x", "summary": "x",
                               "indices": [{"name": "NIFTY 50", "price": 25280.4, "change_pct": -0.96}], "sections": []})
    assert "25,280.40" in html and "25,280.40" in text                                              # the tables, as before


def test_the_us_brief_waits_for_the_days_run_of_every_stock_but_not_for_long(monkeypatch):
    def et(h, m):
        return datetime(2026, 12, 24, h, m, tzinfo=pictures._TZ["US"])
    facts = {"kind": "market", "region": "US", "day": "2026-12-24", "weekly": False, "indices": [{"name": "S&P 500", "price": 7430.93, "change_pct": 0.71}], "pics": {}}
    monkeypatch.setattr(content, "market_facts", lambda *a: facts)
    monkeypatch.setattr(job, "make_issue", lambda f, region: {"id": "x", "pics": f["pics"]})
    monkeypatch.setattr(job, "save", lambda i: i)
    monkeypatch.setattr(job, "load", lambda iid: None)
    assert job.build_market("US", THU, now=et(16, 52)) is None                                      # the day's run is due at 16:55
    assert job.build_market("US", THU, now=et(17, 16)) == {"id": "x", "pics": {}}                   # late: the brief goes without the market's picture
    facts["pics"] = {"market": {"up": 443}}
    assert job.build_market("US", THU, now=et(17, 2))["pics"]["market"]["up"] == 443                # in: it goes at once
    assert not content.pictures_due("US", {**facts, "pics": {}, "weekly": True}, et(16, 52))        # the week's figures are all held by Saturday
    assert not content.pictures_due("IN", {**facts, "pics": {}}, et(16, 52) + timedelta(days=1))


def test_the_ai_never_sees_the_pictures_figures(monkeypatch):
    seen = []
    monkeypatch.setattr(write, "ai_summary", lambda f: seen.append(f) or "Words.")
    write.summary({"kind": "market", "region": "IN", "day": "2026-12-24", "weekly": False, "indices": [], "pics": {"market": {"up": 312}}})
    assert seen and "pics" not in seen[0]
