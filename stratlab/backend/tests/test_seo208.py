"""seo208 (ideas207 A1-A3): the public IPO pages, an Indian company's sub-pages and the daily market pages.

Each is drawn on the server from data StratLab already stores (no source is read to draw one), answers one search with its own title, h1,
description, canonical address, table, questions (FAQPage structured data, word for word the page's) and dated source line; a page with
nothing to show is not drawn (404, kept out of search results and the sitemap); the sitemaps list what is drawn; nothing reads as advice;
and the pages need no app script to read (a small sorting script of the site's own at most)."""
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import pytest

from app import company_subpages, corp_actions, daily_pages, db, ipo, ipo_pages, screens, seo_kit, stock_pages
from tests import fake_ipo, world

NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ADVICE = re.compile(r"\b(buy|sell|hold|accumulate|avoid|target|undervalued|overvalued|recommend\w*|outperform\w*|should|cheap|expensive|bullish|bearish)\b", re.I)
SITE = "https://stratlab.studio"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    seo_kit.forget()
    seo_kit.forget_fx()
    ipo_pages._hist.update(raw=None, rows=[])
    stock_pages._thin.clear()
    yield built
    seo_kit.forget()
    built["close"]()


def main_text(html: str) -> str:
    m = re.search(r"<main.*?</main>", html, re.S)
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", m.group(0) if m else html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).replace("&amp;", "&").replace("&#x27;", "'")


def ld(html: str) -> list[dict]:
    out = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        got = json.loads(raw)
        out += got if isinstance(got, list) else [got]
    return out


def faq_of(html: str) -> list[tuple[str, str]]:
    page = next((x for x in ld(html) if x.get("@type") == "FAQPage"), None)
    return [(q["name"], q["acceptedAnswer"]["text"]) for q in (page or {}).get("mainEntity", [])]


def canonical(html: str) -> str | None:
    m = re.search(r'<link rel="canonical" href="([^"]+)"', html)
    return m.group(1) if m else None


def robots(html: str) -> str:
    return re.search(r'<meta name="robots" content="([^"]+)"', html).group(1)


def title(html: str) -> str:
    import html as H
    return H.unescape(re.search(r"<title>([^<]*)</title>", html).group(1))


def sound(html: str, *, indexed: bool = True):
    """What every page here keeps: one h1, a title of the site's pattern, a description, robots and canonical that agree, valid structured
    data whose questions are the page's own, a dated source line, no advice word, and no script but the site's own small ones."""
    assert len(re.findall(r"<h1[ >]", html)) == 1
    assert title(html).endswith(" · StratLab")
    assert re.search(r'<meta name="description" content="[^"]{40,}"', html)
    assert robots(html) == ("index,follow" if indexed else "noindex,follow")
    assert (canonical(html) is not None) == indexed
    text = main_text(html)
    assert not ADVICE.search(text), ADVICE.search(text)
    for q, a in faq_of(html):
        assert q in text.replace("&#x27;", "'") or q.replace("'", "&#x27;") in text, q
    srcs = re.findall(r'<script src="([^"]+)"', html)
    assert all(s.startswith(("/stocks/sort.js", "/stocks/pv.js")) for s in srcs), srcs           # no app bundle: the page reads without it
    assert len(html) < 200_000
    if indexed:
        assert 'data-source' in html and "Facts, not advice." in text


def urls(xml: bytes | str) -> dict[str, str | None]:
    root = ET.fromstring(xml)
    return {u.find(NS + "loc").text: (u.find(NS + "lastmod").text if u.find(NS + "lastmod") is not None else None) for u in root}


# ---------- A1: IPOs ----------
def test_the_ipo_index_lists_each_stage_with_links_dates_and_questions(w):
    fake_ipo.seed()
    r = w["client"].get("/ipo/in")
    assert r.status_code == 200 and "s-maxage=300" in r.headers["cache-control"]
    html = r.text
    sound(html)
    assert canonical(html) == SITE + "/ipo/in" and title(html) == "IPOs in India: open, upcoming and recently listed · StratLab"
    text = main_text(html)
    for h in ("Open for bidding now", "Upcoming", "Closed, awaiting listing", "Listed recently", "Offer documents filed"):
        assert f">{h}</h2>" in html, h
    assert 'href="/ipo/in/bonfiglioli-transmissions"' in html and 'href="/ipo/in/zetwerk-manufacturing-businesses"' in html
    assert "46.06 times" in text                      # the open issue's bids so far
    assert "▲ 65.71%" in text and "▼ 8.44%" in text   # how the listed ones opened and stand, green up, red down
    assert "Zenith Foods" not in text and "Rays of Belief" not in text     # withdrawn and a Social Stock Exchange raise: in no stage
    assert seo_kit.GMP_NOTE in text
    assert re.search(r'<a class="btn" href="https://stratlab.studio/invest/ipos\?from=ipo"[^>]*rel="nofollow">Sign in for IPO alerts</a>', html)
    qs = dict(faq_of(html))
    assert qs["Which IPOs are open today?"].startswith("As of 28 Oct 2026: Bonfiglioli Transmissions (closes 30 Oct 2026)")
    assert "data-sortable" in html and "/stocks/sort.js?v=" in html


def test_an_open_issue_page_answers_its_dates_band_lot_size_and_bids(w):
    fake_ipo.seed()
    html = w["client"].get("/ipo/in/bonfiglioli-transmissions").text
    sound(html)
    assert canonical(html) == SITE + "/ipo/in/bonfiglioli-transmissions"
    assert title(html).startswith("Bonfiglioli Transmissions IPO: dates, price band, lot size and subscription")
    text = main_text(html)
    for bit in ("Bidding closes on 30 Oct 2026 at 5:00 pm.", "₹558 to ₹586 a share", "25 shares", "₹14,650", "4 Nov 2026 (expected)",
                "Qualified institutional buyers", "120.78 times", "Revenue from operations", "2,013.53", "Sonia Bonfiglioli", "Red herring prospectus"):
        assert bit in text, bit
    qs = dict(faq_of(html))
    assert qs["What is the lot size of the Bonfiglioli Transmissions IPO?"] == "One lot is 25 shares. At the top of the price band, one lot costs ₹14,650."
    assert qs["What is the grey market premium (GMP) of the Bonfiglioli Transmissions IPO?"] == seo_kit.GMP_NOTE
    assert any(x.get("@type") == "BreadcrumbList" for x in ld(html))
    # the documents go to the regulator's and the exchange's own sites, never followed
    assert re.search(r'href="https://www\.sebi\.gov\.in/[^"]+" rel="noopener nofollow"', html)
    assert "Sign in for the summary and alerts" in text


def test_a_listed_issue_says_how_it_listed_and_links_the_company(w):
    fake_ipo.seed()
    html = w["client"].get("/ipo/in/tonbo-imaging").text
    sound(html)
    text = main_text(html)
    assert title(html).startswith("Tonbo Imaging IPO: listing price, subscription and dates")
    assert "It opened at ₹1,160.00 against an issue price of ₹700.00 (+65.71%)." in text
    assert "135.90 times" in text
    assert dict(faq_of(html))["What was the listing price of the Tonbo Imaging IPO?"].startswith("It opened at ₹1,160.00 on its first day of trading, +65.71%")


def test_an_issue_with_only_a_document_filed_is_a_page_kept_out_of_search(w):
    fake_ipo.seed()
    html = w["client"].get("/ipo/in/hunger-pangs").text
    sound(html, indexed=False)
    assert "Offer document filed with SEBI on 24 Oct 2026" in main_text(html)


def test_other_spellings_redirect_and_an_unknown_issue_is_a_404(w):
    fake_ipo.seed()
    c = w["client"]
    r = c.get("/ipo/in/in-bonfig", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/ipo/in/bonfiglioli-transmissions"
    r = c.get("/ipo/in/Bonfiglioli-Transmissions", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/ipo/in/bonfiglioli-transmissions"
    for p in ("/ipo", "/ipo/IN", "/ipo/in/"):
        r = c.get(p, follow_redirects=False)
        assert r.status_code == 301 and r.headers["location"] == "/ipo/in", p
    r = c.get("/ipo/in/no-such-issue")
    assert r.status_code == 404 and robots(r.text) == "noindex,follow" and canonical(r.text) is None
    assert c.get("/ipo/in/rays-of-belief").status_code == 404      # a Social Stock Exchange raise is not an IPO
    assert c.get("/ipo/us").status_code == 404


def test_the_archive_lists_the_history_issues_the_live_list_no_longer_holds(w):
    fake_ipo.seed()
    from app import ipo_history
    old = {"id": "in-oldco", "market": "IN", "segment": "mainboard", "name": "Old Listing Company Limited", "symbol": "OLDCO", "open": "2025-03-03",
           "close": "2025-03-05", "listing": "2025-03-10", "price": 100.0, "low": 95.0, "high": 100.0, "lot": 150,
           "perf": {"issue_price": 100.0, "listing_price": 112.0, "listing_change_pct": 12.0, "latest": 90.0, "change_pct": -10.0, "latest_date": "2026-10-27",
                    "listed": "2025-03-10", "basis": "prices"}}
    db.set_setting(ipo_history.HIST_KEY, json.dumps({"as_of": "2026-10-28T05:00:00+00:00", "rows": [old]}))
    c = w["client"]
    html = c.get("/ipo/in/listed").text
    sound(html)
    text = main_text(html)
    assert "Old Listing Company" in text and "Tonbo Imaging" in text and "Bonfiglioli" not in text
    page = c.get("/ipo/in/old-listing-company")
    assert page.status_code == 200 and "Listed on 10 Mar 2025." in main_text(page.text)
    assert SITE + "/ipo/in/old-listing-company" in urls(c.get("/sitemaps/ipo.xml").content)


def test_a_rupee_amount_carries_its_dollar_figure_at_the_stored_rate(w):
    fake_ipo.seed()
    db.set_setting("fxhist:USD", json.dumps({"sbi": {"2026-10-27": 88.0}, "rbi": {}, "at": "2026-10-27T10:00:00+00:00"}))
    from app import money_fx
    money_fx.forget()
    seo_kit.forget_fx()
    text = main_text(w["client"].get("/ipo/in/bonfiglioli-transmissions").text)
    assert "₹14,650 (about $166) at the top of the band" in text           # 14,650 / 88
    assert "₹2,533.81 crore (about $287.9 million)" in text
    assert "Dollar figures at SBI's TT buying rate of ₹88.00 a dollar on 27 Oct 2026." in text


def test_drawing_an_ipo_page_reads_no_source_and_is_drawn_once_a_while(w, monkeypatch):
    fake_ipo.seed()

    def boom(*a, **k):
        raise AssertionError("a public page read a source")
    for name in ("perf_for", "live_refresh", "read_doc", "performance"):
        monkeypatch.setattr(ipo, name, boom)
    monkeypatch.setattr(ipo, "_wire", {k: boom for k in ipo._wire})
    loads = []
    real = ipo.load
    monkeypatch.setattr(ipo, "load", lambda m: loads.append(m) or real(m))
    c = w["client"]
    for p in ("/ipo/in", "/ipo/in/bonfiglioli-transmissions", "/ipo/in/tonbo-imaging", "/ipo/in/listed"):
        assert c.get(p).status_code == 200, p
    n = len(loads)
    for p in ("/ipo/in", "/ipo/in/listed"):
        assert c.get(p).status_code == 200
    assert len(loads) == n                            # kept: the lists aren't read again within the five minutes


def test_the_ipo_sitemap_lists_the_staged_issues_and_the_index_names_the_new_files(w):
    fake_ipo.seed()
    c = w["client"]
    got = urls(c.get("/sitemaps/ipo.xml").content)
    for p in ("/ipo/in", "/ipo/in/listed", "/ipo/in/bonfiglioli-transmissions", "/ipo/in/m-k-sons-fine-jewels", "/ipo/in/sfc-environmental-technologies",
              "/ipo/in/tonbo-imaging"):
        assert SITE + p in got, p
    for p in ("/ipo/in/hunger-pangs", "/ipo/in/zenith-foods", "/ipo/in/rays-of-belief"):
        assert SITE + p not in got, p
    assert all(d is None or d <= "2026-10-28" for d in got.values())
    index = c.get("/sitemap.xml").text
    for n in ("ipo", "markets"):
        assert f"{SITE}/sitemaps/{n}.xml" in index, n
    assert f"{SITE}/sitemaps/stocks-in-more.xml" not in index          # no sub-page gathered yet: no empty file
    assert c.get("/sitemaps/stocks-in-more.xml").status_code == 404


def test_head_and_etag_work_on_the_ipo_pages(w):
    fake_ipo.seed()
    c = w["client"]
    r = c.get("/ipo/in")
    tag = r.headers.get("etag")
    assert tag
    assert c.get("/ipo/in", headers={"If-None-Match": tag}).status_code == 304
    assert c.head("/ipo/in").status_code == 200
    # the site's own script may run on these pages (its sorting and its pageview beacon); no other
    assert "script-src 'self'" in r.headers["content-security-policy"]


# ---------- A2: a company's sub-pages ----------
def _reliance(c):
    assert c.get("/stocks/in/RELIANCE").status_code == 200          # its page built and stored, as a visit or the indexer does
    return json.loads(db.get_setting("stocks:page:IN:RELIANCE"))["facts"]


def test_a_stored_page_keeps_its_latest_shareholding_and_its_count_of_actions(w):
    f = _reliance(w["client"])
    assert f["holding"]["quarter"] and f["holding"]["promoters"] > 0 and "pledge" not in f["holding"]
    assert set(f["acts"]) == {"div", "other"}


def test_the_dividends_page_lists_every_stored_dividend_with_its_dates(w):
    c = w["client"]
    _reliance(c)
    r = c.get("/stocks/in/RELIANCE/dividends")
    assert r.status_code == 200
    html = r.text
    sound(html)
    assert canonical(html) == SITE + "/stocks/in/RELIANCE/dividends"
    assert title(html).startswith("Reliance Industries Ltd (RELIANCE) dividend history: ex-dates and amounts")
    text = main_text(html)
    assert "Dividend history" in text and "₹10.00" in text and "₹5.50" in text
    qs = dict(faq_of(html))
    assert qs["When is Reliance Industries Ltd's next ex-dividend date?"].startswith("2 Nov 2026")
    # the links between the company's pages
    assert 'href="/stocks/in/RELIANCE/shareholding"' in html and 'aria-current="page"' in html
    crumbs = next(x for x in ld(html) if x.get("@type") == "BreadcrumbList")["itemListElement"]
    assert [x["name"] for x in crumbs][-2:] == ["Reliance Industries Ltd", "Dividends"]


def test_the_shareholding_page_shows_the_latest_quarter_only_as_free_does(w):
    c = w["client"]
    f = _reliance(c)
    html = c.get("/stocks/in/RELIANCE/shareholding").text
    sound(html)
    text = main_text(html)
    q = f["holding"]["quarter"]
    assert f"at the end of {q}" in text and "Promoters and promoter group" in text
    assert "Twelve quarters of shareholding" in text and "Sign in to see twelve quarters" in text
    # one quarter's figures: no table of quarters
    assert len(re.findall(r"<tr>", html.split("Who owns the shares")[1].split("</table>")[0])) <= 7


def test_the_results_page_has_the_quarters_newest_first(w):
    c = w["client"]
    f = _reliance(c)
    html = c.get("/stocks/in/RELIANCE/results").text
    sound(html)
    text = main_text(html)
    qs = [q["quarter"] for q in f["quarters"]]
    assert text.index(qs[-1]) < text.index(qs[0])


def test_a_sub_page_with_nothing_to_show_leads_to_the_company_and_is_not_linked(w, monkeypatch):
    c = w["client"]
    _reliance(c)
    # (changed on purpose, 31 Dec 2026, the owner's list of moved pages: it was a 404 with a link to the company's page; now it leads there itself)
    r = c.get("/stocks/in/RELIANCE/corporate-actions", follow_redirects=False)       # only dividends stored: nothing for this page
    assert r.status_code == 301 and r.headers["location"] == "/stocks/in/RELIANCE" and "max-age=3600" in r.headers["cache-control"]
    page = c.get("/stocks/in/RELIANCE").text
    assert 'href="/stocks/in/RELIANCE/dividends"' in page and "/stocks/in/RELIANCE/corporate-actions" not in page
    # a bonus stored for it: the page is drawn and linked
    seo_kit.forget()
    bonus = corp_actions.row("IN", "RELIANCE", corp_actions.parse_purpose("Bonus 1:1")[0], date(2024, 10, 28), record=date(2024, 10, 28))
    hist = corp_actions.hist_load("IN", "RELIANCE")
    corp_actions.hist_save("IN", "RELIANCE", hist["rows"] + [bonus])
    r = c.get("/stocks/in/RELIANCE/corporate-actions")
    assert r.status_code == 200
    sound(r.text)
    assert "Bonus 1:1 (1 new share for every 1 held)" in main_text(r.text)
    assert dict(faq_of(r.text))["Has Reliance Industries Ltd issued bonus shares?"].startswith("Yes: Bonus 1:1")


def test_peers_follow_the_index_and_stay_unsorted_as_on_the_company_page(w):
    c = w["client"]
    f = _reliance(c)
    ind = f["industry"][-1]
    rows = [{"symbol": "RELIANCE", "name": "Reliance Industries Ltd", "industry": ind, "sector": f["industry"][0], "market_cap": 1_800_000.0, "pe": 22.0,
             "price_at": f["price_at"], "roe": 9.0}]
    for s, cap in (("ONGC", 300_000.0), ("IOC", 200_000.0), ("BPCL", 150_000.0)):
        rows.append({"symbol": s, "name": f"{s} Ltd", "industry": ind, "sector": f["industry"][0], "market_cap": cap, "pe": 8.0, "price_at": f["price_at"], "roe": 12.0})
    db.set_setting(screens.INDEX_KEY + "IN", json.dumps({"at": "2026-10-28T05:00:00+00:00", "rows": rows}))
    with screens._mem_lock:
        screens._mem.clear()
    seo_kit.forget()
    r = c.get("/stocks/in/RELIANCE/peers")
    assert r.status_code == 200
    sound(r.text)
    text = main_text(r.text)
    assert "ONGC Ltd" in text and "BPCL Ltd" in text and "Sorting the peers" in text
    table = re.search(r'<div class="cotbl dt[^>]*><table><caption class="skip">Reliance Industries Ltd and its peers.*?</table>', r.text, re.S).group(0)
    assert "data-sortable" not in re.search(r'<div class="cotbl dt[^>]*>', table).group(0)        # sorting the peers is Basic's
    assert 'href="/stocks/in/ONGC"' in table and table.index("ONGC") < table.index("BPCL")       # largest first


def test_sub_pages_redirect_other_spellings_and_have_no_us_pages(w):
    c = w["client"]
    _reliance(c)
    r = c.get("/stocks/in/reliance/dividends", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/stocks/in/RELIANCE/dividends"
    r = c.get("/stocks/IN/RELIANCE/results", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/stocks/in/RELIANCE/results"
    assert c.get("/stocks/us/AAPL/dividends").status_code == 404
    assert c.get("/stocks/in/NOSUCHCO/dividends").status_code == 404
    assert c.get("/stocks/in/RELIANCE/prices.json").status_code in (200, 404, 503)     # the chart's own address is untouched


def test_a_sub_page_reads_no_source(w, monkeypatch):
    c = w["client"]
    _reliance(c)

    def boom(*a, **k):
        raise AssertionError("a sub-page read a source")
    monkeypatch.setattr(corp_actions, "fetch_history", boom)
    seo_kit.forget()
    for s in ("dividends", "shareholding", "results"):
        assert c.get(f"/stocks/in/RELIANCE/{s}").status_code == 200, s


def test_the_gathering_keeps_each_pages_sub_pages_for_the_sitemap(w, monkeypatch):
    c = w["client"]
    _reliance(c)
    screens.build_index("IN")
    subs = json.loads(db.get_setting(stock_pages.BUILT_KEY + "IN"))["subs"]
    assert set(subs["RELIANCE"]) >= {"d", "h", "r"}
    got = urls(c.get("/sitemaps/stocks-in-more.xml").content)
    for s in ("dividends", "shareholding", "results"):
        assert f"{SITE}/stocks/in/RELIANCE/{s}" in got, s
    assert f"{SITE}/stocks/in/RELIANCE/corporate-actions" not in got
    assert f"{SITE}/sitemaps/stocks-in-more.xml" in c.get("/sitemap.xml").text
    monkeypatch.setattr(company_subpages, "SITEMAP_COMPANIES", 0)
    assert company_subpages.sitemap_rows(SITE) == []                 # listed in steps: none past the step's count


# ---------- A3: the daily pages ----------
def seed_daily():
    from app import deals, positioning, results, surveillance, vix
    day = "2026-10-27"
    db.set_setting(surveillance.KEY, json.dumps({"fo_ban": {"as_of": day, "checked": "2026-10-27T13:00:00+00:00", "rows": {"symbols": ["IDEA", "SAIL"]}}}))
    db.set_setting(surveillance.CHANGES_KEY, json.dumps([{"id": "a", "day": day, "symbol": "SAIL", "list": "fo_ban", "was": None, "now": "fo_ban"},
                                                         {"id": "b", "day": "2026-10-26", "symbol": "RBLBANK", "list": "fo_ban", "was": "fo_ban", "now": None}]))
    surveillance._cache.clear()
    positioning.store_day("cash", day, {"as_of": day, "fii": {"buy": 12000.5, "sell": 13500.25, "net": -1499.75}, "dii": {"buy": 11000.0, "sell": 9000.0, "net": 2000.0}})
    positioning.clear_cache()
    t = date(2026, 10, 27)
    vix.store({(t - timedelta(days=i)).isoformat(): [12.0 + i % 5, 13.0 + i % 5, 11.5 + i % 5, 12.5 + i % 5] for i in range(0, 60) if (t - timedelta(days=i)).weekday() < 5})
    vix.forget()
    results.save("IN", [results.row("IN", "RELIANCE", date(2026, 10, 30), "Financial results for the quarter ended September 2026", name="Reliance Industries", when="amc")])
    corp_actions.save("IN", [corp_actions.row("IN", "ITC", corp_actions.parse_purpose("Interim Dividend - Rs 6.50 Per Share")[0], date(2026, 11, 2), record=date(2026, 11, 2))])
    corp_actions.forget_cached()
    db.set_setting(deals.DAY_KEY + day, json.dumps([{"id": "d1", "kind": "block", "label": "Block deal", "symbol": "RELIANCE", "date": day, "filed": day,
                                                     "who": "SOME FUND LTD", "side": "bought", "qty": 1000000, "price": 1400.0, "value": 1.4e9}]))
    deals._cache.clear()


def test_each_daily_page_draws_its_stored_list_with_the_date_in_its_title(w):
    seed_daily()
    c = w["client"]
    checks = {
        "fo-ban-list": ("F&O ban list today: 27 Oct 2026", ("IDEA", "SAIL", "Entered the ban", "RBLBANK")),
        "fii-dii": ("FII DII data today: 27 Oct 2026", ("−₹1,499.75 crore", "₹2,000.00 crore")),
        "india-vix": ("India VIX today: 27 Oct 2026", ("12.50", "sessions")),
        "results-calendar": ("Results calendar this week: 28 Oct 2026", ("30 Oct 2026", "after the close")),
        "ex-dividend": ("Ex-dividend dates this week: 28 Oct 2026", ("ITC", "₹6.50", "2 Nov 2026")),
        "bulk-block-deals": ("Bulk and block deals today: 27 Oct 2026", ("Some Fund", "10,00,000", "₹140.00 crore")),
    }
    for slug, (head, bits) in checks.items():
        r = c.get(f"/market/in/{slug}")
        assert r.status_code == 200, slug
        html = r.text
        sound(html)
        assert title(html).startswith(head), (slug, title(html))
        assert canonical(html) == f"{SITE}/market/in/{slug}"
        text = main_text(html)
        for b in bits:
            assert b in text, (slug, b)
        assert faq_of(html), slug
    fii = c.get("/market/in/fii-dii").text
    assert '<span data-dir="down">−₹1,499.75 crore</span>' in fii and '<span data-dir="up">₹2,000.00 crore</span>' in fii


def test_the_hub_says_each_pages_figure_and_links_it(w):
    seed_daily()
    fake_ipo.seed()
    html = w["client"].get("/market/in").text
    sound(html)
    text = main_text(html)
    for slug in daily_pages.PAGES[1:]:
        assert f'href="/market/in/{slug}"' in html, slug
    assert "2 stocks in the ban" in text and "1 open, 3 upcoming" in text


def test_a_daily_page_with_nothing_stored_is_kept_out_of_search(w):
    r = w["client"].get("/market/in/fii-dii")
    assert r.status_code == 200
    sound(r.text, indexed=False)


def test_the_markets_sitemap_and_the_india_hub_and_footer_link_the_new_pages(w):
    c = w["client"]
    seed_daily()
    got = urls(c.get("/sitemaps/markets.xml").content)
    # every page with something stored, with the day of its data; the 52-week highs wait for a breadth run (nothing stored here: noindex)
    assert {f"{SITE}{daily_pages.path(s)}" for s in daily_pages.PAGES if s != "52-week-high"} == set(got)
    assert got[f"{SITE}/market/in/fo-ban-list"] == "2026-10-27" and got[f"{SITE}/market/in"] == "2026-10-28"
    hub = c.get("/stocks/in").text
    assert 'data-market-data' in hub and 'href="/ipo/in"' in hub and 'href="/market/in/fo-ban-list"' in hub
    assert re.search(r'<footer.*href="https://stratlab.studio/ipo/in">IPOs</a>', hub, re.S)
    # the company page route still answers for a company whose symbol isn't a daily page's
    assert c.get("/stocks/in/RELIANCE").status_code == 200


def test_the_sorting_script_is_small_and_kept_long(w):
    r = w["client"].get("/stocks/sort.js")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/javascript") and len(r.content) < 2000
    assert "max-age=86400" in r.headers["cache-control"]


def test_the_apps_issue_page_names_its_public_page_to_share(w):
    fake_ipo.seed()
    from tests.fake_db import headers
    c = w["client"]
    got = c.get("/invest/ipos/in-bonfig", headers=headers("free-token")).json()
    assert got["public_page"] == "/ipo/in/bonfiglioli-transmissions"
    assert c.get(got["public_page"]).status_code == 200
    us = c.get("/invest/ipos/us-1100000-1", headers=headers("free-token")).json()
    assert us["public_page"] is None                 # a US offering has no public page


def test_a_mistyped_public_address_is_a_page_not_a_line_of_code(w):
    """31 Dec 2026: "/market/us", "/market/in/fii" and any other address no page answers showed {"detail":"Not Found"} in a visitor's browser."""
    browser = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
    for a in ("/market/us", "/market/in/nosuch", "/stocks/in/TCS/nosuch", "/themes/in/a/b/c", "/investors/us", "/blog/tag/x"):
        r = w["client"].get(a, headers=browser)
        assert r.status_code == 404 and r.headers["content-type"].startswith("text/html"), a
        assert "No page at this address" in r.text and 'content="noindex,follow"' in r.text and 'href="/market/in"' in r.text, a
    assert w["client"].get("/market/us", headers={"Accept": "application/json"}).json() == {"detail": "Not Found"}, "a program keeps its answer"
    assert w["client"].get("/nosuch-api", headers=browser).json() == {"detail": "Not Found"}, "the app's own addresses are as they were"
