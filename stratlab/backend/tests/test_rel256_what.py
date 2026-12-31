"""Release 256: the one line on what a company does (app/what_it_does). Seen on the live site on 31 Dec: 11 of 48 large companies had none (Reliance, Airtel, Exxon,
Coca-Cola), and others had a sentence on their plans or their sites. Every text here is one the live site held that day."""
import pytest

from app import what_it_does as W


@pytest.fixture(autouse=True)
def fresh():
    W._cache.clear()
    yield
    W._cache.clear()


@pytest.mark.parametrize("text,line", [
    # the first sentence is its law, the last is its work
    ("The Company was established in 1981. A joint venture agreement was signed between the Government of India and Suzuki Motor Corporation (SMC), Japan in 1982. "
     "The Company became a subsidiary of SMC in 2002.It is the market leader in passenger vehicle segment in India. In terms of production volume and sales, the Company is now "
     "SMC’s largest subsidiary. SMC currently holds 56.28% of its equity stake. The principal activities of the Company are manufacturing, purchase and sale of motor vehicles, "
     "components and spare parts.", "The principal activities of the Company are manufacturing, purchase and sale of motor vehicles, components and spare parts"),
    ("NTPC (National Thermal Power Corporation) Ltd along with its subsidiaries/ associates & JVs is primarily involved in generation and sale of bulk power to State power "
     "utilities. Other business of the group includes providing consultancy, project management & supervision, energy trading, oil & gas exploration and coal mining.",
     "NTPC (National Thermal Power Corporation) Ltd along with its subsidiaries/ associates & JVs is primarily involved in generation and sale of bulk power to State power utilities"),
    ("Avenue Supermarts Limited (DMart) is a national supermarket chain, with a focus on value-retailing. We offer a wide range of products with a focus on the Foods.",
     "Avenue Supermarts Limited (DMart) is a national supermarket chain, with a focus on value-retailing"),
    ("HCL Tech is a leading global IT services company, which is ranked amongst the top five Indian IT services companies in terms of revenues.", "HCL Tech is a leading global IT services company"),
    ("Nestle India Limited is a subsidiary of Nestle which is a Swiss MNC. The company operates in the Food segment.", "The company operates in the Food segment"),
    ('Walmart Inc. ("Walmart," the "Company" or "we") is a people-led, technology-powered omnichannel retailer.', "Walmart Inc. is a people-led, technology-powered omnichannel retailer"),
])
def test_the_sentence_on_its_work_is_the_line(text, line):
    assert W.best(text)[1] == line


@pytest.mark.parametrize("text,line", [
    ("Reliance Industries Limited is an Indian multinational conglomerate headquartered in Mumbai. Its businesses include energy, petrochemicals, natural gas, retail, entertainment, "
     "telecommunications, mass media, and textiles. Reliance is the largest public company in India by market capitalisation and revenue.",
     "Its businesses include energy, petrochemicals, natural gas, retail, entertainment, telecommunications, mass media, and textiles"),
    ("The Coca-Cola Company is an American multinational corporation founded in January 1892, headquartered in Atlanta, Georgia. It manufactures, sells and markets soft drinks "
     "including Coca-Cola, other non-alcoholic beverage concentrates and syrups, and alcoholic beverages.",
     "It manufactures, sells and markets soft drinks including Coca-Cola, other non-alcoholic beverage concentrates and syrups, and alcoholic beverages"),
    ("ExxonMobil Holdings Corporation is an American multinational oil and gas corporation headquartered in Spring, Texas, a suburb of Houston.",
     "ExxonMobil Holdings Corporation is an American multinational oil and gas corporation"),
    ("UnitedHealth Group Incorporated is an American multinational company based in Eden Prairie, Minnesota, specializing in health insurance and health care services.",
     "UnitedHealth Group Incorporated is an American multinational company, specializing in health insurance and health care services"),
])
def test_an_entry_s_line_leaves_off_where_it_is_based_and_when_it_began(text, line):
    assert W.best(text)[1] == line


@pytest.mark.parametrize("text", [
    "We are organized based on the products and services we offer.", "Our core strategy is to grow our business globally within the parameters of our operating margin target.",
    "Our mission is to build the future of human connection and the technology that makes it possible.",
    "As of March 31, 2021, the company has a 333 million+ client base and 21 million+ registered merchants to whom it offers payment services.",
    "Ambani's family has about 50% shareholding in the conglomerate.", "Reliance Industries Limited holds key business stakes, including 66.43% in Jio Platforms (RJIL).",
    "Tata Consultancy Services is the flagship company and a part of Tata group.", "From its own filings: 10-K; 8-K", "", None])
def test_plans_owners_and_history_are_never_the_line(text):
    assert W.best(text) == (0, "")


def test_its_own_words_come_first_and_the_entry_is_credited(monkeypatch):
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: None)
    entry = {"extract": "Acme Limited is an Indian paint company headquartered in Pune.", "url": "https://en.wikipedia.org/wiki/Acme"}
    assert W.said("IN", "ACME", "Acme makes wall paints.  It sells them in India.", entry) == {"text": "Acme makes wall paints", "url": None}
    assert W.said("IN", "ACME2", None, entry) == {"text": "Acme Limited is an Indian paint company", "url": entry["url"]}
    assert W.line("IN", "ACME2") == ""                     # its own description alone: an encyclopedia's words are never given as the company's


def test_a_page_opened_before_the_entry_was_read_gets_its_line_with_the_entry(monkeypatch):
    from app.intel import routes, theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: None)
    monkeypatch.setattr(routes, "hub", None)
    first = routes.what_line("IN", "LATE", {"symbol": "LATE", "name": "Late Ltd", "about": {"wiki": None, "profile": None}})
    assert first == {"what": None, "what_url": None}
    entry = {"extract": "Late Ltd manufactures valves and pumps for water works.", "url": "https://en.wikipedia.org/wiki/Late"}
    assert routes.what_line("IN", "LATE", {"about": {"wiki": entry}}) == {"what": "Late Ltd manufactures valves and pumps for water works", "what_url": entry["url"]}


def test_a_public_page_credits_the_encyclopedia_by_a_link_and_its_licence_never_by_name(monkeypatch):
    import re

    from app import stock_pages, what_it_does
    monkeypatch.setattr(what_it_does, "said", lambda *a, **k: {"text": "Acme makes paint", "url": "https://en.wikipedia.org/wiki/Acme"})
    line = stock_pages._what_line("in", "ACME", "Acme")
    assert 'href="https://en.wikipedia.org/wiki/Acme"' in line and "CC BY-SA" in line
    assert "wikipedia" not in re.sub(r"<[^>]*>", " ", line).lower()
    monkeypatch.setattr(what_it_does, "said", lambda *a, **k: {"text": "Acme makes paint", "url": None})
    assert "<a " not in stock_pages._what_line("in", "ACME", "Acme")
