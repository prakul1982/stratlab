"""Release 256: the one line on what a company does (app/what_it_does). Seen on the live site on 31 Dec: 11 of 48 large companies had none (Reliance, Airtel, Exxon,
Coca-Cola), and others had a sentence on their plans or their sites. Every text here is one the live site held that day."""
import pytest

from app import what_it_does as W


@pytest.fixture(autouse=True)
def fresh():
    W._cache.clear()
    yield
    W._cache.clear()


# (changed on purpose, ov r1's one gate: a line is printed whole, by the company's name, only where the sentence proves itself (app/one_sentence);
# what does not is not cut or repaired, so HCL Tech's sentence, with a rank in it, gives way to the next source)
@pytest.mark.parametrize("name,text,line", [
    # the first sentence is its law, the last is its work
    ("Maruti Suzuki India Limited",
     "The Company was established in 1981. A joint venture agreement was signed between the Government of India and Suzuki Motor Corporation (SMC), Japan in 1982. "
     "The Company became a subsidiary of SMC in 2002.It is the market leader in passenger vehicle segment in India. In terms of production volume and sales, the Company is now "
     "SMC’s largest subsidiary. SMC currently holds 56.28% of its equity stake. The principal activities of the Company are manufacturing, purchase and sale of motor vehicles, "
     "components and spare parts.", "Maruti Suzuki India Limited's principal activities are manufacturing, purchase and sale of motor vehicles, components and spare parts"),
    ("NTPC Limited",
     "NTPC (National Thermal Power Corporation) Ltd along with its subsidiaries/ associates & JVs is primarily involved in generation and sale of bulk power to State power "
     "utilities. Other business of the group includes providing consultancy, project management & supervision, energy trading, oil & gas exploration and coal mining.",
     "NTPC Limited is primarily involved in generation and sale of bulk power to State power utilities"),
    ("Avenue Supermarts Limited",
     "Avenue Supermarts Limited (DMart) is a national supermarket chain, with a focus on value-retailing. We offer a wide range of products with a focus on the Foods.",
     "Avenue Supermarts Limited is a national supermarket chain, with a focus on value-retailing"),
    ("HCL Technologies Limited", "HCL Tech is a leading global IT services company, which is ranked amongst the top five Indian IT services companies in terms of revenues.", ""),
    ("Nestle India Limited", "Nestle India Limited is a subsidiary of Nestle which is a Swiss MNC. The company operates in the Food segment.", "Nestle India Limited is in the Food business"),
    ("Walmart Inc.", 'Walmart Inc. ("Walmart," the "Company" or "we") is a people-led, technology-powered omnichannel retailer.',
     "Walmart Inc. is a people-led, technology-powered omnichannel retailer"),
])
def test_the_sentence_on_its_work_is_the_line(name, text, line):
    assert W.tidy(text, "US" if "Walmart" in name else "IN", name) == line


@pytest.mark.parametrize("name,text,line", [
    ("Reliance Industries Limited",
     "Reliance Industries Limited is an Indian multinational conglomerate headquartered in Mumbai. Its businesses include energy, petrochemicals, natural gas, retail, entertainment, "
     "telecommunications, mass media, and textiles. Reliance is the largest public company in India by market capitalisation and revenue.",
     "Reliance Industries Limited's businesses include energy, petrochemicals, natural gas, retail, entertainment, telecommunications, mass media, and textiles."),
    ("Coca-Cola Co",
     "The Coca-Cola Company is an American multinational corporation founded in January 1892, headquartered in Atlanta, Georgia. It manufactures, sells and markets soft drinks "
     "including Coca-Cola, other non-alcoholic beverage concentrates and syrups, and alcoholic beverages.",
     "Coca-Cola Co manufactures, sells and markets soft drinks including Coca-Cola, other non-alcoholic beverage concentrates and syrups, and alcoholic beverages."),
    ("Exxon Mobil Corp", "ExxonMobil Holdings Corporation is an American multinational oil and gas corporation headquartered in Spring, Texas, a suburb of Houston.",
     "Exxon Mobil Corp is an American multinational oil and gas corporation headquartered in Spring, Texas, a suburb of Houston."),
])
def test_an_entry_s_line_leaves_off_its_beginnings_and_its_ranks(name, text, line):
    assert W.proved(text, name)[0] == line


@pytest.mark.parametrize("text", [
    "We are organized based on the products and services we offer.", "Our core strategy is to grow our business globally within the parameters of our operating margin target.",
    "Our mission is to build the future of human connection and the technology that makes it possible.",
    "As of March 31, 2021, the company has a 333 million+ client base and 21 million+ registered merchants to whom it offers payment services.",
    "Ambani's family has about 50% shareholding in the conglomerate.", "Reliance Industries Limited holds key business stakes, including 66.43% in Jio Platforms (RJIL).",
    "Tata Consultancy Services is the flagship company and a part of Tata group.", "From its own filings: 10-K; 8-K", "", None])
def test_plans_owners_and_history_are_never_the_line(text):
    for name in ("Reliance Industries Limited", "Tata Consultancy Services Limited"):
        assert W.proved(text, name) == () and W.tidy(text, "IN", name) == ""


def test_its_own_words_come_first_and_the_entry_is_credited(monkeypatch):
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: None)
    entry = {"extract": "Acme Limited is an Indian paint company headquartered in Pune.", "url": "https://en.wikipedia.org/wiki/Acme"}
    assert W.said("IN", "ACME", "Acme makes wall paints and primers.  It sells them in India.", entry, "Acme Limited") == {"text": "Acme makes wall paints and primers", "url": None}
    assert W.said("IN", "ACME2", None, entry, "Acme Limited") == {"text": "Acme is an Indian paint company headquartered in Pune", "url": entry["url"]}
    assert W.line("IN", "ACME2") == ""                     # its own description alone: an encyclopedia's words are never given as the company's


def test_a_page_opened_before_the_entry_was_read_gets_its_line_with_the_entry(monkeypatch):
    from app.intel import routes, theme_routes
    monkeypatch.setattr(theme_routes, "kept_about", lambda region: lambda s: None)
    monkeypatch.setattr(routes, "hub", None)
    first = routes.what_line("IN", "LATE", {"symbol": "LATE", "name": "Late Ltd", "about": {"wiki": None, "profile": None}})
    assert first == {"what": None, "what_url": None}
    entry = {"extract": "Late Ltd manufactures valves and pumps for water works.", "url": "https://en.wikipedia.org/wiki/Late"}
    assert routes.what_line("IN", "LATE", {"name": "Late Ltd", "about": {"wiki": entry}}) == {"what": "Late manufactures valves and pumps for water works", "what_url": entry["url"]}


def test_a_public_page_credits_the_encyclopedia_by_a_link_and_its_licence_never_by_name(monkeypatch):
    import re

    from app import stock_pages, what_it_does
    monkeypatch.setattr(what_it_does, "said", lambda *a, **k: {"text": "Acme makes paint", "url": "https://en.wikipedia.org/wiki/Acme"})
    line = stock_pages._what_line("in", "ACME", "Acme")
    assert 'href="https://en.wikipedia.org/wiki/Acme"' in line and "CC BY-SA" in line
    assert "wikipedia" not in re.sub(r"<[^>]*>", " ", line).lower()
    monkeypatch.setattr(what_it_does, "said", lambda *a, **k: {"text": "Acme makes paint", "url": None})
    assert "<a " not in stock_pages._what_line("in", "ACME", "Acme")
