"""Moved pages (Search Console, 30 Dec 2026): an address Google holds for a page that moved leads on to where it is now (301), by a rule and never
a list: an issue renamed, a weekly article whose theme was renamed or that a newer one replaced, a US ticker renamed, a company's page with
nothing to show; and a public page never links an address that is a 404 by design."""
import json
from datetime import date, datetime, timezone

import pytest

from app import blog, blog_tidy, company_subpages, db, ipo, ipo_pages, public_themes, seo_kit, stock_pages
from tests import fake_ipo, world


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    seo_kit.forget()
    ipo_pages._hist.update(raw=None, rows=[])
    for x in (stock_pages._thin, stock_pages._no_page, stock_pages._no_page_kept, stock_pages._renames_memo):
        x.clear()
    yield built
    for x in (stock_pages._thin, stock_pages._no_page, stock_pages._no_page_kept, stock_pages._renames_memo):
        x.clear()
    built["close"]()


def to(c, path):
    r = c.get(path, follow_redirects=False)
    return r.status_code, r.headers.get("location")


@pytest.mark.parametrize("old", ["bonfiglioli-transmissions-4943", "bonfiglioli-transmissions-limite", "bonfiglioli-transmissions-red-herring-prospectus",
                                 "bonfiglioli-transmissions-draft-red-herring-prospectus", "bonfiglioli-transmissions-private-limited"])
def test_an_issues_old_address_leads_to_the_issue(w, old):
    fake_ipo.seed()
    assert to(w["client"], f"/ipo/in/{old}") == (301, "/ipo/in/bonfiglioli-transmissions")


def test_an_address_whose_other_words_are_a_name_leads_nowhere(w):
    fake_ipo.seed()
    for other in ("bonfiglioli-transmissions-europe", "bonfiglioli", "red-herring-prospectus", "4943"):
        assert to(w["client"], f"/ipo/in/{other}")[0] == 404, other


def test_a_renamed_issue_keeps_its_old_address(w):
    """Fails before: the name read from the offer document gave one address and the exchange's name another, and the first became a 404."""
    fake_ipo.seed()
    live = ipo.load("IN")
    ipo.save("IN", live["rows"], live.get("checked") or {})
    rows = [{**r, "name": "Gearworks India Limited"} if r["id"] == "in-bonfig" else r for r in ipo.load("IN")["rows"]]
    ipo.save("IN", rows, {})
    seo_kit.forget()
    assert to(w["client"], "/ipo/in/bonfiglioli-transmissions") == (301, "/ipo/in/gearworks-india")
    assert w["client"].get("/ipo/in/gearworks-india").status_code == 200


def weekly(slug, day, market="IN", published=True):
    blog.upsert_research({"slug": slug, "kind": "research", "market": market, "title": slug, "summary": "Facts.", "blocks": [{"t": "p", "text": "Facts."}],
                          "published_at": datetime(2026, 12, day, 4, tzinfo=timezone.utc).isoformat()})
    if not published:
        blog.set_published(slug, False)


def test_a_weekly_article_gone_leads_to_the_newest_on_its_theme(w):
    weekly("weekly-airline-and-travel-in-2026-w50", 9, published=False)
    weekly("weekly-airlines-in-2026-w51", 16)
    weekly("weekly-airlines-in-2026-w52", 23)
    weekly("weekly-airlines-us-2026-w52", 24, market="US")
    c = w["client"]
    assert to(c, "/blog/weekly-airline-and-travel-in-2026-w50") == (301, "/blog/weekly-airlines-in-2026-w52")       # hidden: a newer one took its place
    assert to(c, "/blog/weekly-airlines-and-travel-in-2026-w51") == (301, "/blog/weekly-airlines-in-2026-w52")      # its theme renamed
    assert to(c, "/blog/weekly-airlines-in-2026-w51")[0] == 200                                                      # still there: itself
    assert to(c, "/blog/weekly-cement-in-2026-w51")[0] == 404 and to(c, "/blog/no-such-post")[0] == 404
    assert blog_tidy.weekly_theme("weekly-airlines-and-travel-in-2026-w51") == "airlines and travel"


def test_a_former_tickers_name_is_read_from_the_reports_filed_under_it(monkeypatch):
    """PSKY answered 404 once its own stored page was gone: SKYD's filings still carry the old ticker in their file names."""
    kept = {stock_pages.CIKS_KEY: {"rows": {"SKYD": 2041610, "GOOGL": 1652044, "GOOG": 1652044}}}
    monkeypatch.setattr(stock_pages, "_setting", lambda k: kept.get(k))
    monkeypatch.setattr(stock_pages, "_put", lambda k, v: kept.__setitem__(k, json.loads(json.dumps(v))))
    monkeypatch.setattr(stock_pages, "us_page_of_cik", lambda cik: {2041610: "SKYD"}.get(cik))
    monkeypatch.setattr(stock_pages, "companies", lambda region: stock_pages.Listed({"SKYD": {"name": "Skydance Corp", "sym": "SKYD", "bse": None}} if region == "US" else {}))
    stock_pages._renames_memo.clear()
    url = "https://www.sec.gov/Archives/edgar/data/%s/000204161026000054/%s"
    f = {"filings": [{"url": url % (2041610, "skyd-20260930.htm")}, {"url": url % (2041610, "psky-20260630.htm")}, {"url": url % (2041610, "psky-20260804x8k.htm")},
                     {"url": url % (2041610, "ex99-1.htm")}, {"url": url % (2041610, "form10k-2025.htm")}, {"url": None}]}
    assert stock_pages.former_tickers("SKYD", f) == {"PSKY": 2041610}
    assert stock_pages.renamed_to("US", "PSKY") is None
    stock_pages.keep_former_tickers("SKYD", f)
    assert stock_pages.renamed_to("US", "PSKY") == "SKYD" and stock_pages.rename_aliases("US") == {"PSKY": ["SKYD"]}
    stock_pages.keep_former_tickers("GOOGL", {"filings": [{"url": url % (1652044, "goog-20260630.htm")}]})                 # its other class, listed today
    assert set(kept[stock_pages.RENAMED_KEY]["rows"]) == {"PSKY"}
    stock_pages._renames_memo.clear()


def test_a_renamed_companys_sub_page_leads_to_the_same_page_of_the_company_now(w, monkeypatch):
    monkeypatch.setattr(stock_pages, "renamed_to", lambda region, s: "RELIANCE" if s == "OLDREL" else None)
    assert to(w["client"], "/stocks/in/OLDREL/dividends") == (301, company_subpages.subpage_path("RELIANCE", "dividends"))
    assert to(w["client"], "/stocks/in/NOSUCHCO/dividends")[0] == 404


def test_a_symbol_that_is_no_company_is_kept_so_nothing_links_its_404(w):
    stock_pages._mark_thin("US", "THINCO", True)
    assert stock_pages.no_page_symbols("US") == set()               # nothing to show yet: a page all the same
    stock_pages._mark_thin("US", "THINCO", True, True)              # its next build finds a fund
    stock_pages._no_page.clear()
    stock_pages._no_page_kept.clear()
    assert stock_pages.no_page_symbols("US") == {"THINCO"} and "THINCO" in stock_pages.thin_symbols("US")
    stock_pages._mark_thin("US", "THINCO", False)
    stock_pages._no_page_kept.clear()
    assert stock_pages.no_page_symbols("US") == set()


# ---- 31 Dec: PSKY was still a 404, as SKYD's stored page had not been built again since the rule above ----
@pytest.fixture
def skyd(monkeypatch):
    url = "https://www.sec.gov/Archives/edgar/data/%s/000204161026000054/%s"
    page = lambda price_at, *files: {"ts": 9e12, "facts": {"symbol": "X", "v": stock_pages.FACTS_VERSION, "price": 10.0, "price_at": price_at, "filings": [{"url": url % f} for f in files]}}      # noqa: E731
    kept = {stock_pages.CIKS_KEY: {"rows": {"SKYD": 2041610, "AAA": 1, "BBB": 2}},
            "stocks:page:US:SKYD": page("2026-12-30", (2041610, "skyd-20260930.htm"), (2041610, "psky-20260630.htm")),
            "stocks:page:US:AAA": page("2026-12-30", (1, "form-20260630.htm")), "stocks:page:US:BBB": page("2026-12-30", (2, "form-20260930.htm"))}
    writes = []
    monkeypatch.setattr(stock_pages, "_setting", lambda k: kept.get(k))
    monkeypatch.setattr(stock_pages, "_put", lambda k, v: writes.append(k) or kept.__setitem__(k, json.loads(json.dumps(v))))
    monkeypatch.setattr(stock_pages, "us_page_of_cik", lambda cik: {2041610: "SKYD", 1: "AAA", 2: "BBB"}.get(cik))
    monkeypatch.setattr(stock_pages, "companies", lambda region: stock_pages.Listed({s: {"name": s, "sym": s, "bse": None} for s in ("SKYD", "AAA", "BBB")} if region == "US" else {}))
    monkeypatch.setattr(stock_pages.db, "all_settings_with_prefix", lambda p: [(k, json.dumps(v)) for k, v in kept.items() if k.startswith(p)])
    stock_pages._renames_memo.clear()
    stock_pages._formers_seen.clear()
    yield kept, writes, stock_pages.Pages(gather=lambda region, co: pytest.fail("no page is built for this"))
    stock_pages._renames_memo.clear()
    stock_pages._formers_seen.clear()


def test_a_former_ticker_is_kept_when_the_stored_page_is_served(skyd, monkeypatch):
    kept, writes, pages = skyd
    monkeypatch.setattr(stock_pages, "fresh", lambda stored, region: True)
    assert stock_pages.renamed_to("US", "PSKY") is None
    assert pages.get("US", "SKYD", {})["price"] == 10.0
    assert stock_pages.renamed_to("US", "PSKY") == "SKYD"
    pages.mem.clear()
    pages.get("US", "SKYD", {})
    assert writes.count(stock_pages.RENAMED_KEY) == 1                                       # once, not on every view
    kept.pop(stock_pages.RENAMED_KEY)
    stock_pages._formers_seen.clear()
    pages._as_served("US", "SKYD", kept["stocks:page:US:SKYD"]["facts"])                    # an older copy, served while its build goes on
    assert set(kept[stock_pages.RENAMED_KEY]["rows"]) == {"PSKY"}


def test_the_evenings_pass_over_the_stored_pages_keeps_every_former_ticker_in_one_write(skyd):
    from datetime import datetime, timezone
    kept, writes, pages = skyd
    pages.refresh_prices("US", lambda region, symbol: [], gap=0, now=datetime(2026, 12, 31, 23, 30, tzinfo=timezone.utc))
    assert set(kept[stock_pages.RENAMED_KEY]["rows"]) == {"PSKY"}                           # "form", in two registrants' files, is no ticker
    assert stock_pages.renamed_to("US", "PSKY") == "SKYD" and writes.count(stock_pages.RENAMED_KEY) == 1


# ---- 31 Dec: India's renamed companies the same way (TAJGVK, now KRISHNAGVK), and no public page links to a page that isn't there ----
NSE_PDF = "https://nsearchives.nseindia.com/corporate/%s"


@pytest.fixture
def india(monkeypatch):
    f = {"symbol": "KRISHNAGVK", "name": "Krishna GVK Luxury Hotels Ltd", "v": stock_pages.FACTS_VERSION, "price": 293.0, "price_at": "2026-12-30", "filings": [
        {"url": NSE_PDF % "cdaga_14122026172033_CML77924.pdf"}, {"url": NSE_PDF % "TAJGVK_12112026125342_UFR30092026.pdf"},
        {"url": NSE_PDF % "KRISHNAGVK_20122026100000_x.pdf"}, {"url": NSE_PDF % "TCS_01122026100000_joint.pdf"}, {"url": None}]}
    kept = {"stocks:page:IN:KRISHNAGVK": {"ts": 9e12, "facts": f}}
    cos = {"IN": {s: {"name": s, "sym": s, "bse": None} for s in ("KRISHNAGVK", "TCS", "FUNDCO")}, "US": {"IBM": {"name": "IBM", "sym": "IBM", "bse": None}}}
    monkeypatch.setattr(stock_pages, "_setting", lambda k: kept.get(k))
    monkeypatch.setattr(stock_pages, "_put", lambda k, v: kept.__setitem__(k, json.loads(json.dumps(v))))
    monkeypatch.setattr(stock_pages, "companies", lambda region: stock_pages.Listed(cos[region]))
    monkeypatch.setattr(stock_pages, "list_degraded", lambda region: False)
    monkeypatch.setattr(stock_pages, "no_page_symbols", lambda region: {"FUNDCO"} if region == "IN" else set())
    monkeypatch.setattr(stock_pages, "us_page_of_cik", lambda cik: None)
    stock_pages._renames_memo.clear()
    stock_pages._formers_seen.clear()
    yield kept, f
    stock_pages._renames_memo.clear()
    stock_pages._formers_seen.clear()


def test_an_indian_companys_old_symbol_is_read_from_the_exchanges_own_files(india, monkeypatch):
    kept, f = india
    monkeypatch.setattr(stock_pages, "fresh", lambda stored, region: True)
    assert stock_pages.renamed_to("IN", "TAJGVK") is None
    stock_pages.Pages(gather=lambda region, co: pytest.fail("no page is built for this")).get("IN", "KRISHNAGVK", {})
    assert stock_pages.renamed_to("IN", "TAJGVK") == "KRISHNAGVK"
    assert stock_pages.rename_aliases("IN") == {"TAJGVK": ["KRISHNAGVK"]}                   # so search finds it, and a listed company's own symbol (TCS) is no old one
    assert stock_pages.page_path("IN", "TAJGVK") == "/stocks/in/KRISHNAGVK"


def test_an_indian_companys_old_symbol_opens_its_page_when_signed_in(monkeypatch):
    """1 Jan 2027: /stocks/in/TAJGVK led to KRISHNAGVK while the signed-in page said "Couldn't find TAJGVK"."""
    from types import SimpleNamespace

    from app.intel.net import NotFound
    from app.intel.company import Research
    row = {"symbol": "KRISHNAGVK", "name": "KRISHNA GVK", "type": "EQ", "exchange": "NSE", "token": 1}
    asked = []

    def first_read(tasks):                     # the page goes no further here: whose figures it asks for is all this test reads
        tasks["scr"][1]()
        raise LookupError
    r = object.__new__(Research)
    r.kite = SimpleNamespace(equity=lambda s: row if s == "KRISHNAGVK" else None, by_symbol=lambda s: None, search=lambda *a: [], ALIASES={})
    r._kite = lambda: True
    r._fundamentals = lambda sym, code=None: asked.append(sym)
    r._run = first_read
    monkeypatch.setattr(Research, "renamed_in", staticmethod(lambda s: {"TAJGVK": "KRISHNAGVK", "GONE": "ALSOGONE"}.get(s)))
    with pytest.raises(LookupError):
        r._company_in("TAJGVK")
    assert asked == ["KRISHNAGVK"]
    for s in ("TYPO", "GONE"):                 # no rename known, or the new symbol isn't listed either: still no such company
        with pytest.raises(NotFound):
            r._company_in(s)


def test_public_pages_link_only_to_pages_that_are_there(india):
    assert stock_pages.page_path("IN", "TCS") == "/stocks/in/TCS" and stock_pages.page_path("US", "IBM") == "/stocks/us/IBM"
    for region, gone in (("IN", "EMBASSY"), ("IN", "FUNDCO"), ("US", "KVUE")):              # a trust, a symbol that is no company, a company bought
        assert stock_pages.page_path(region, gone) is None and stock_pages.linked(region, gone, "It") == "It"
        assert f"/{gone}" not in stock_pages._links(region, [(gone, "It")])
        assert blog.company_path(region, gone) is None
        assert blog.inline_html({"a": "It", "href": f"/stocks/{region.lower()}/{gone}"}) == "It"          # a post written while it was listed
    assert blog.inline_html({"a": "TCS", "href": "/stocks/in/TCS"}) == '<a href="/stocks/in/TCS">TCS</a>'
    assert blog.inline_html({"a": "Movers", "href": "/stocks/in/movers"}) == '<a href="/stocks/in/movers">Movers</a>'


def test_an_unread_list_of_companies_drops_no_link(india, monkeypatch):
    monkeypatch.setattr(stock_pages, "list_degraded", lambda region: True)
    assert stock_pages.page_path("US", "KVUE") == "/stocks/us/KVUE"                         # answers "ask again", not 404, until the list is back
