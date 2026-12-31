"""ov r1 (31 Dec 2026): the encyclopedia entry kept for a company whose own words give no line (app/company_entries), and where its sentence stands."""
from datetime import datetime, timezone
from types import SimpleNamespace as N

import pytest

from app import company_entries as C
from app import what_it_does as W

NIGHT = datetime(2026, 12, 31, 22, 30, tzinfo=timezone.utc)          # 4 AM India
EXXON = {"title": "ExxonMobil", "url": "https://en.wikipedia.org/wiki/ExxonMobil",
         "extract": "Exxon Mobil Corporation is an American multinational oil and gas corporation headquartered in Texas. It was founded in 1999."}


@pytest.fixture
def store(monkeypatch):
    from app import db
    kept = {}
    monkeypatch.setattr(db, "get_setting", lambda k, *a: kept.get(k))
    monkeypatch.setattr(db, "get_settings", lambda ks: {k: kept[k] for k in ks if k in kept})
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    return kept


class Wiki:
    _down_until = 0.0

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def company(self, name):
        self.asked.append(name)
        return self.pages.get(name)


def test_the_largest_without_a_line_of_their_own_are_read_once_and_only_so_many_a_night(store, monkeypatch):
    monkeypatch.setattr(C, "PER_NIGHT", 3)
    monkeypatch.setattr(C, "A_PASS", 2)
    wiki = Wiki({"Exxon Mobil Corp": EXXON})
    listed = {"US": [("AAPL", "Apple Inc"), ("XOM", "Exxon Mobil Corp"), ("V", "Visa Inc"), ("KO", "Coca-Cola Co")], "IN": [("RELIANCE", "Reliance Industries Ltd")]}
    says = lambda s, n: s == "AAPL"          # noqa: E731
    go = lambda now=NIGHT: C.tick(now, wiki, ("IN", "US"), listed, says)          # noqa: E731
    assert go(datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)) is None          # not by day
    assert go()["read"] == 2 and wiki.asked == ["Reliance Industries Ltd", "Exxon Mobil Corp"]          # both markets in turn, the largest first
    st = go()
    assert st["read"] == 3 and st["found"] == 1 and not st["todo"] and go() is None and len(wiki.asked) == 3
    assert C.kept("US", "XOM")["url"] == EXXON["url"] and C.kept("US", "V") is None          # looked for, and none: kept as that
    go(datetime(2027, 1, 1, 22, 30, tzinfo=timezone.utc))
    assert wiki.asked[3:] == ["Coca-Cola Co"]          # the next night goes on where it stopped
    assert "1 asked for, 0 found" in C.words()


def test_with_the_site_away_nobody_is_kept_as_having_no_entry(store):
    wiki = Wiki({})
    wiki._down_until = 9e12
    C.tick(NIGHT, wiki, ("US",), {"US": [("V", "Visa Inc")]}, lambda s, n: False)
    assert not [k for k in store if k.startswith(C.KEY)]


def test_the_company_page_shows_the_entrys_sentence_with_its_address(store, monkeypatch):
    from app import stock_pages
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: "")
    W._cache.clear() if hasattr(W._cache, "clear") else None
    C.keep("US", "XOMZ", EXXON, NIGHT)
    html = stock_pages._what_line("US", "XOMZ", "Exxon Mobil Corp")
    assert "Exxon Mobil is an American multinational oil and gas corporation" in html and EXXON["url"] in html and "CC BY-SA" in html
    # with no words at all the public page says nothing: never the class it is filed under
    assert stock_pages._what_line("US", "NOSUCHZ", "Nosuch Holdings Inc") == ""


def test_a_quote_on_the_company_page_has_one_stop(store, monkeypatch):
    from app import stock_pages
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: "We are a leading producer of commercial aircraft and offer a family of commercial jetliners for airlines.")
    html = stock_pages._what_line("US", "BAZ", "Boeing Co")
    assert "In its own words: “We are a leading producer" in html and "airlines”.</p>" in html


def test_a_company_deck_credits_the_entry(store):
    from app.company_engine.docs.sections import opening
    from tests.company_engine import fake_company as F
    m = F.cement()
    m = m.model_copy(update={"header": m.header.model_copy(update={"name": "Exxon Mobil Corp", "region": "US"})})
    q = m.business.model_copy(update={"summary": None, "entry": N(text=EXXON["extract"], source_ref=N(ref=EXXON["url"]))})
    ctx = opening.Ctx(m.model_copy(update={"business": q}))
    cell = opening._said(ctx, opening._about(ctx))
    assert cell[1] == {"text": "Wikipedia", "url": EXXON["url"]} and cell[2]["text"].endswith("CC BY-SA).") and "multinational oil and gas" in cell[0]["text"]
    page = opening.business(ctx)          # and the page doesn't say they are the company's own documents
    table = next(b for b in page.blocks if b.id == "how_it_earns")
    assert table.columns[1]["label"] == "What it says"
    q = m.business.model_copy(update={"summary": N(text="Exxon Mobil Corp explores for and produces crude oil and natural gas.")})
    own = opening.business(opening.Ctx(m.model_copy(update={"business": q})))
    assert next(b for b in own.blocks if b.id == "how_it_earns").columns[1]["label"] == "In its own documents"


# the largest companies whose own article the check turned away (31 Dec 2026): an accent or an apostrophe the list's name lacks, a name written as one word, a legal
# ending with its stop, letters that stand for the name
@pytest.mark.parametrize("name, title, first", [
    ("McDonalds Corp", "McDonald's", "McDonald's Corporation is an American multinational fast food restaurant chain."),
    ("Nestle India Limited", "Nestlé India", "Nestlé India Limited is the Indian subsidiary of Nestlé which is a Swiss multinational company."),
    ("Exxon Mobil Corporation", "ExxonMobil", "Exxon Mobil Corporation is an American multinational oil and gas corporation."),
    ("Verizon Communications Inc", "Verizon", "Verizon Communications Inc. is an American telecommunications company."),
    ("International Business Machines Corp", "IBM", "International Business Machines Corporation, doing business as IBM, is an American multinational technology company."),
    ("Spotify Technology S.A.", "Spotify", "Spotify is a Swedish music streaming service provider."),
    ("Lowes Companies Inc", "Lowe's", "Lowe's Companies, Inc. is an American retail company specializing in home improvement."),
])
def test_a_companys_own_article_is_found_however_the_list_writes_its_name(name, title, first):
    from app.intel import news
    r = {"title": title, "extract": first, "description": ""}
    clean = news.legal_stripped(name)
    assert news.is_about(clean, title) and news.fits_company(name, r) or news.names_itself(name, r)


@pytest.mark.parametrize("name, title, first", [
    ("Tata Steel Ltd", "Tata Group", "The Tata Group is an Indian multinational conglomerate."),
    ("Exxon Mobil Corporation", "Mobil Oil Corporation", "Mobil Oil Corporation is a petroleum brand owned and operated by ExxonMobil."),
    ("International Business Machines Corp", "Commodore International", "Commodore International Corporation was a home computer manufacturer."),
    ("One 97 Communications Ltd", "Viva Communications", "Viva Communications Inc. is a Philippine media company."),
])
def test_another_companys_article_is_still_turned_away(name, title, first):
    from app.intel import news
    r = {"title": title, "extract": first, "description": ""}
    assert not (news.is_about(news.legal_stripped(name), title) and news.fits_company(name, r)) and not news.names_itself(name, r)


def test_a_themes_part_prints_the_entrys_line_and_credits_it():
    """The entries were kept and read, and lost on the way to the page: every document is made from a fresh copy of its words (`Ctx.fresh`)."""
    from tests.theme_engine import r2b_fixtures as F
    from app.theme_engine import files
    from app.theme_engine.narrative.text import short_name
    model, about = F.golden(next(s for s in F.golden_slugs() if "cement" in s.lower()))
    lead = max((s for x in model.layers for s in x.members if s in model.companies), key=lambda s: (model.companies[s].figures["revenue"].value or 0) if "revenue" in model.companies[s].figures else 0)
    name = model.companies[lead].company.name
    line = f"{short_name(name)} is an Indian company that makes grey cement, white cement and ready-mix concrete."
    words = W.Words({k: v for k, v in (about or {}).items() if k != lead})
    words.entries = {lead: {"text": line, "url": "https://en.wikipedia.org/wiki/X"}}
    spec = str(files.document(model, "analysis", words, None))
    assert line in spec and "is from Wikipedia, CC BY-SA." in spec
    assert "Wikipedia" not in str(files.document(model, "analysis", dict(words), None))
