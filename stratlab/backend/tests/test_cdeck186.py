"""cdeck186: the company deck carries the company page's other sections (price, margins, quarters, cash and debt, holders, peers, the AI
read, events), each from stored data, skipped when nothing is stored, and passes the deck's layout gates in both files.

The fixture (tests/fixtures/cdeck186/views.json.gz) is the production deep-dive view of TCS, HDFC Bank, Xpro India and Apple on 11 Dec
2026 with, under "company", the stored shareholding, peers and daily closes the company page read that day; TCS's AI read, filings list
and results dates are made up for the test (the shapes the stores keep)."""
import copy
import gzip
import io
import json
import os

import pytest
from pptx import Presentation
from pypdf import PdfReader

from app import company_deck, deck
from tests.test_deepdive import api  # noqa: F401  (api is a fixture)

HERE = os.path.dirname(__file__)
with gzip.open(os.path.join(HERE, "fixtures", "cdeck186", "views.json.gz"), "rt") as _f:
    VIEWS = json.load(_f)
NEW = ["Share price over the year", "Margins and returns by year", "Quarterly results", "Cash flow and debt", "Who owns it", "Peers",
       "The AI read", "Events and filings"]


def view(name: str) -> dict:
    v = copy.deepcopy(VIEWS[name])
    v["cover"] = v.get("about")
    return v


def sparse() -> dict:
    """A small company with little stored: three years, three quarters, nothing on its page, no reads or checklist."""
    v = view("xpro")
    n = v["numbers"]
    n["years"], n["quarters"] = n["years"][-3:], n["quarters"][-3:]
    v.update(documents=v["documents"][:2], checklist=None, reads=None, card=None, company={"region": "IN"})
    return v


def titles(v) -> list[str]:
    return [s.title for s in deck.plan(v)[0]]


def slide(v, title):
    return next(s for s in deck.plan(v)[0] if s.title == title)


def texts(s) -> str:
    out = [s.title, s.subtitle or ""]
    for b in s.blocks:
        out += [str(p) for p in b.get("paras") or []] + [str(t) for it in b.get("items") or [] for t in (it if isinstance(it, tuple) else ())]
    return " ".join(out)


def test_every_section_of_the_company_page_is_in_the_deck_from_what_is_stored():
    t = titles(view("tcs"))
    assert all(x in t for x in NEW), t
    # picture first, each among the deep dive's own pages, which all stay
    assert t.index("Share price over the year") == t.index("At a glance") + 1
    assert t.index("Margins and returns by year") == t.index("Sales and net profit") + 1
    assert t.index("Quarterly results") + 1 == t.index("The last eight quarters")
    assert t.index("Cash flow and debt") + 1 == t.index("Capex and cash")
    assert t.index("Events and filings") < t.index("Investor checklist (1 of 2)") and t[-1] == "Sources"
    old = titles({k: x for k, x in view("tcs").items() if k != "company"})
    assert [x for x in t if x not in NEW] == old


def test_each_page_says_its_figures_with_their_period_and_source():
    v = view("tcs")
    bars = v["company"]["price"]["bars"]
    p = slide(v, "Share price over the year")
    lo, hi = min(b["l"] for b in bars), max(b["h"] for b in bars)
    assert f"₹{lo:,.2f} to ₹{hi:,.2f}" in p.subtitle and deck._day(bars[-1]["t"]) in p.subtitle
    assert next(b for b in p.blocks if b["kind"] == "lines")["series"][1][0] == "NIFTY 50"        # against its index, both set to 100
    assert "Source: the exchange's daily prices (NSE)" in texts(p)
    h = slide(v, "Who owns it")
    assert "Dec 2023 to Sep 2026" in h.subtitle and "71.77%" in texts(h) and "shareholding pattern" in texts(h)
    pe = slide(v, "Peers")
    tb = next(b for b in pe.blocks if b["kind"] == "table")
    own = next(i for i, r in enumerate(tb["rows"]) if r[0] == "Tata Consultancy Services Ltd")
    assert all(tb["colors"][(own, j)] == deck.BLUE for j in range(len(tb["head"]))) and own in tb["strong"]       # the company marked
    assert tb["rows"][-1][0] == "Median of the peers shown" and "same industry" in texts(pe)
    ai = slide(v, "The AI read")
    assert "written by AI on" in ai.subtitle and company_deck.AI_NOTE in texts(ai)
    assert next(b for b in ai.blocks if b["kind"] == "hbars")["vals"][0] == 31.0
    ev = slide(v, "Events and filings")
    items = next(b for b in ev.blocks if b["kind"] == "timeline")["items"]
    assert [x["at"] for x in items] == sorted((x["at"] for x in items), reverse=True) and items[0]["ahead"] and "Results due" in items[0]["text"]
    m = slide(v, "Margins and returns by year")
    assert "financial years ending March" in m.subtitle and "Source: the company's reported annual results" in texts(m)
    assert "Sep 2026 quarter" in slide(v, "Quarterly results").subtitle


def test_a_section_with_nothing_stored_is_skipped_not_drawn_empty():
    t = titles(sparse())
    assert not {"Share price over the year", "Who owns it", "Peers", "The AI read", "Events and filings"} & set(t)
    assert {"Margins and returns by year", "Quarterly results", "Cash flow and debt"} <= set(t)        # from the reported figures
    v = view("tcs")
    v["company"]["price"]["bars"] = v["company"]["price"]["bars"][:company_deck.PRICE_MIN - 1]
    v["company"]["holding"] = []
    v["company"]["peers"] = {**v["company"]["peers"], "rows": []}
    v["company"]["ai"] = {"summary": "", "segments": []}
    v["company"]["page"], v["company"]["results"] = {}, {}
    assert not set(NEW[4:] + NEW[:1]) & set(titles(v))
    v = view("tcs")
    v["company"]["price"]["index"] = None                 # no stored index: the company's own closes, no index line
    p = slide(v, "Share price over the year")
    assert len(next(b for b in p.blocks if b["kind"] == "lines")["series"]) == 1 and "NIFTY" not in texts(p)
    bank = titles(view("hdfcbank"))
    assert "Cash flow and debt" not in bank and "Who owns it" in bank          # capex and free cash flow don't describe a lender
    assert "Who owns it" not in titles(view("aapl"))                            # no quarterly pattern for a US company
    tb = next(b for b in slide(view("hdfcbank"), "Peers").blocks if b["kind"] == "table")
    assert "Net margin" not in tb["head"] and "EBITDA margin" not in tb["head"]     # no column of dashes


DECKS = ["tcs", "hdfcbank", "aapl", "sparse"]


def deck_of(name):
    return sparse() if name == "sparse" else view(name)


def overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax + aw > bx + 0.01 and bx + bw > ax + 0.01 and ay + ah > by + 0.01 and by + bh > ay + 0.01


@pytest.mark.parametrize("name", DECKS)
def test_every_page_passes_the_layout_gates(name):
    slides, _ = deck.plan(deck_of(name))
    for s in slides:
        where = f"{name}: {s.title}"
        assert deck.probe(s) == [], where           # nothing cut, trimmed, broken, no ellipsis, no table past its box
        for b in s.blocks:
            x, y, w, h = b["box"]
            assert x >= deck.M - 0.01 and x + w <= deck.W_IN - deck.M + 0.01 and y + h <= (deck.BOT if s.kind == "content" else 6.95) + 0.01, where
            if b["kind"] == "text":
                assert b.get("floor", deck.BODY_MIN) >= deck.BODY_MIN or s.kind == "cover", where
            if b["kind"] == "table":
                lay = deck.table_layout(b, w, h)
                assert lay["size"] >= deck.BODY_MIN and len(lay["rows"]) == len(b["rows"]), where
                assert y + sum(lay["heights"]) <= min([o["box"][1] for o in s.blocks if o["box"][1] > y + 0.01] + [deck.BOT]) + 0.03, where
            if b["kind"] == "columns":           # each year or quarter under its column in whole words ("FY2 017" was split)
                labels = deck.column_plot(b, w, h - deck.chart_top(b))["labels"]
                assert company_deck.words_whole(b["cats"], labels), (where, labels)
            if b["kind"] == "stack":              # a stack's label on its one line, above its figure
                assert all(len(deck.wrap(deck.whole_label(lab, 12, w, 1), 12, w)) == 1 for lab, _ in b["items"]), where
        for i, a in enumerate(s.blocks):
            for b in s.blocks[i + 1:]:
                assert not overlap(a["box"], b["box"]), f"{where}: {a['kind']} over {b['kind']}"


@pytest.mark.parametrize("name", DECKS)
def test_the_same_deck_in_pptx_and_pdf_with_no_ellipsis_printed(name):
    v = deck_of(name)
    pdf, pptx = deck.build_pdf(v), deck.build(v)
    assert len(PdfReader(io.BytesIO(pdf)).pages) == len(Presentation(io.BytesIO(pptx)).slides) == len(deck.plan(v)[0])
    for as_pdf in (True, False):
        seen: list = []
        slides, footer = deck.plan(v)
        deck._render(slides, footer, "t", pdf=as_pdf, seen=seen)
        assert not [t for t in seen if deck.ELLIPSIS.search(t)], name
    text = " ".join(sh.text_frame.text for s in Presentation(io.BytesIO(pptx)).slides for sh in s.shapes if sh.has_text_frame)
    assert "None" not in text.replace("None filed", "") and "Screener" not in text


def test_the_deep_dive_pages_say_their_figures_whole():
    assert company_deck.fy("Mar 2017") == "FY17" and company_deck.fy("Sep 2026") == "FY26"
    assert company_deck.year_cats([f"Mar {y}" for y in range(2017, 2027)], 4.3)[0] == "’17"
    assert company_deck.year_cats(["Mar 2025", "Mar 2026"], 4.3) == ["FY25", "FY26"]
    assert company_deck.whole_quote("The industry will settle near this level. As the growth happens and you d") == "The industry will settle near this level."
    assert company_deck.whole_quote("we expect 15% growth.") == "we expect 15% growth."
    assert company_deck.whole_quote("Today we are at a 52% retail mix and th") == "Today we are at a 52% retail mix and"
    assert company_deck.check_value({"label": "Fund raise filed, last 3 months", "value": None, "state": "pass"}) == "None filed"
    assert company_deck.check_value({"label": "Promoter and insider buying", "value": "None", "state": "na"}) == "–"
    assert company_deck.link_text("https://nsearchives.nseindia.com/corporate/TCS_CORPCS_14102026155.pdf") == "nsearchives.nseindia.com"
    head, rows, widths = company_deck.without_empty(["Q", "Sales", "Margin"], [["Dec", "1", "–"], ["Mar", "2", "–"]], [1, 2, 3])
    assert head == ["Q", "Sales"] and rows == [["Dec", "1"], ["Mar", "2"]] and widths == [1, 2]
    v = view("hdfcbank")
    q = slide(v, "The last eight quarters")
    assert company_deck.quarters_title(3) == "The last three quarters" and "The last three quarters" in titles(sparse())
    assert "Financing margin" not in q.blocks[0]["head"]
    plans = slide(v, "Capex and growth plans")
    assert all(not ln.rstrip("”").endswith((" d", " th")) for it in plans.blocks[0]["items"] for ln in it["lines"])


def test_gather_reads_only_what_is_stored(monkeypatch):
    """The deck's data: the stored page, the cached candles, the shareholding in the figures read, the stored peers, the stored AI read
    and the calendar; never a fresh AI call or a source asked."""
    from app import company_tables, main, results
    from app.intel import ai as A
    tcs = VIEWS["tcs"]["company"]
    monkeypatch.setattr(main.stock_page_store, "peek", lambda r, s: {"high52": 3350.0, "low52": 1976.8, "filings": [{"at": "2026-10-14", "title": "x"}]})
    monkeypatch.setattr(company_deck, "_bars_from_cache", lambda s, r: tcs["price"]["bars"])
    monkeypatch.setattr(company_deck, "_index_from_cache", lambda r: None)
    monkeypatch.setattr(company_tables, "_peers", lambda r, s, see: tcs["peers"])
    monkeypatch.setattr(results, "lookup", lambda r, s: {"next": {"date": "2027-01-09"}, "last": None})
    asked = []
    monkeypatch.setattr(A, "get", lambda kind, key: asked.append((kind, key)) or {"summary": "Stored.", "segments": [], "generated_at": 1})
    monkeypatch.setattr(A, "cached", lambda *a, **k: pytest.fail("a fresh AI read"))
    sh = {"cols": ["Jun 2026", "Sep 2026"], "rows": {"Promoters +": [71.77, 71.77], "FIIs +": [10.4, 9.0], "Public +": [5.0, 5.1]}}
    c = company_deck.gather("TCS", "IN", {"p": {"shareholding": sh}})
    assert set(c) == {"region", "page", "price", "holding", "peers", "ai", "results"}
    assert c["holding"][-1]["promoters"] == 71.77 and c["price"]["index"] is None and asked[0] == ("company", ("IN", "TCS", True))
    monkeypatch.setattr(company_tables, "_peers", lambda r, s, see: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(company_deck, "_bars_from_cache", lambda s, r: None)
    c = company_deck.gather("TCS", "IN", {"p": {}})
    assert "peers" not in c and "price" not in c and "holding" not in c          # a part that can't be read is left out


def test_the_company_deck_route_carries_the_new_pages(api, monkeypatch):  # noqa: F811
    from app import main
    c, who, _calls, _usage = api
    monkeypatch.setattr(main.company_deck, "gather", lambda sym, region, base: {"region": region, "holding": VIEWS["tcs"]["company"]["holding"]})
    who["p"] = {"id": "u1", "plan": "pro", "_plan": "pro"}
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "Who owns it" in text and "Margins and returns by year" in text and "Quarterly results" in text
