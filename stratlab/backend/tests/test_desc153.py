"""desc153 (Admin, 7 Dec): Bank of Nova Scotia's article is "Scotiabank", no word of which is in its name, and "Vodafone Group Public Ltd
Co" kept two legal endings, so both had "description: read again, none found". An article whose first sentence opens with the company's
full name is its own; every legal ending is taken off in turn."""
from app.intel import news as N

SCOTIA = {"title": "Scotiabank", "description": "Canadian multinational bank",
          "extract": "The Bank of Nova Scotia, operating as Scotiabank, is a Canadian multinational banking and financial services company."}


def wiki(top, pages):
    w = N.Wikipedia.__new__(N.Wikipedia)
    w.fetch = lambda path, q, ttl=None: {"query": {"search": [{"title": top}] if top else []}}
    w.peek = w.fetch
    w._summary = lambda title, cached=False: pages.get(title)
    return w


def test_legal_endings_come_off_in_turn():
    assert N.legal_stripped("Vodafone Group Public Ltd Co") == "Vodafone Group"
    assert N.legal_stripped("Agnico Eagle Mines Ltd") == "Agnico Eagle Mines"
    assert N.legal_stripped("Bank of Nova Scotia") == "Bank of Nova Scotia"


def test_an_article_opening_with_the_full_name_is_the_companys():
    assert wiki("Scotiabank", {"Scotiabank": SCOTIA}).company("Bank of Nova Scotia")["title"] == "Scotiabank"


def test_a_subsidiary_or_a_building_is_not():
    assert not N.names_itself("Tata Steel", {**SCOTIA, "extract": "Tata Steel Europe is a steel company and a subsidiary of Tata Steel."})
    assert not N.names_itself("Bank of Nova Scotia", {**SCOTIA, "extract": "Bank of Nova Scotia Tower is an office company building."})
    assert N.names_itself("Tata Steel", {**SCOTIA, "extract": "Tata Steel Limited is an Indian multinational steel company."})
    assert not N.names_itself("Fortis Inc.", {**SCOTIA, "extract": "Fortis is a company."})        # one word names many things
    assert wiki("Scotia Square", {"Scotia Square": {**SCOTIA, "title": "Scotia Square", "extract": "Scotia Square is a mall."}}).company(
        "Bank of Nova Scotia") is None
