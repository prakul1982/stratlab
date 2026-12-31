"""ov r1, round 16: the one gate for a sentence on what a company does (app/one_sentence, app/what_it_does.own). It is printed only where it proves
itself: one whole sentence, of this company, saying in the present what it makes, sells or runs. What does not is not repaired: the next source
is read, and last our own fields. Every sentence below was stored for a company and stood on, or nearly on, one of its pages."""
import pytest

from app import one_sentence as O
from app import what_it_does as W


@pytest.mark.parametrize("name,x,out", [
    ("AU Small Finance Bank Ltd", "The Bank is engaged in providing a range of banking and financial services.", "AU Small Finance Bank Ltd is engaged in providing a range of banking and financial services."),
    ("Agree Realty Corp", 'We are a real estate investment trust ("REIT") that owns and develops retail properties.', "Agree Realty Corp is a real estate investment trust that owns and develops retail properties."),
    ("Amkay Products Ltd", "It manufactures personalized healthcare products.", "Amkay Products Ltd manufactures personalized healthcare products."),
    ("Chimera Investment Corp", "We are a diversified real estate company that invests in, originates, and manages primarily residential real estate assets.",
     "Chimera Investment Corp is a diversified real estate company that invests in, originates, and manages primarily residential real estate assets."),
    ("Krsnaa Diagnostics Ltd", "The company operates in the Diagnostics segment.", "Krsnaa Diagnostics Ltd is in the Diagnostics business."),
    ("Sahajanand Medical Technologies", "Its main products include coronary stents and balloons.", "Sahajanand Medical Technologies' main products include coronary stents and balloons."),
    ("RNIT AI Ltd", "The company is a tech-forward company based in Hyderabad, India, that specialises in digital-transformation solutions.",
     "RNIT AI Ltd is a tech-forward company based in Hyderabad, India, that specialises in digital-transformation solutions."),
])
def test_a_sentence_that_proves_itself_is_printed_whole_by_the_companys_name(name, x, out):
    assert O.why_not(x, name) == "" and O.said(x, name) == out


@pytest.mark.parametrize("name,x", [
    # not one whole sentence
    ("Apollo Finvest Ltd", "Department of Defense) providing a comprehensive suite of solutions."), ("Apollo Finvest Ltd", "and sells cables in India."),
    ("Suryoday Small Finance Bank Ltd", "It is a leading Small Finance Bank(SFB) in India."), ("Cipla Ltd", "It makes medicines.It sells them in India."),
    ("IDFC Ltd", "IDFC provides loans (home, car and personal to its customers."), ("Trent Ltd", "Trent sells clothes, shoes and…"), ("MMFL Ltd", "MMFL History Established in 1946 makes forgings."),
    # its grammar broken
    ("Healthpeak Properties Inc", "We are a Maryland corporation and qualify as a self-administered REIT."), ("Lenz Therapeutics Inc", "We are commercializing eye drops and continue to establish distribution partnerships."),
    ("Bampsl Securities Ltd", "The company deals in securities and to provide financial assistance."),
    # another's
    ("Novartis India Ltd", "Novartis is a Swiss multinational pharmaceutical company."), ("Tata Consultancy Services Ltd", "Tata Consultancy Services is the flagship company and a part of Tata group."),
    ("Oracle Financial Services Software Ltd", "Infosys provides software services."), ("Foo Ltd", "Its subsidiary makes cement in Gujarat."), ("Foo Ltd", "Mr. Shah founded the company in his town."),
    # history, awards, holdings, addresses, ranks, figures, claims ahead
    ("Varun Beverages Ltd", "Varun Beverages opened its plant in Goa."), ("ITC Ltd", "ITC is the largest cigarette manufacturer in the country."), ("Punjab National Bank", "It is India's first Swadeshi Bank."),
    ("RPM Ltd", "The company received an award for its paints."), ("Foo Ltd", "Its registered office is in Mumbai."), ("Foo Ltd", "Foo Ltd is listed on the National Stock Exchange."),
    ("Foo Ltd", "Foo Ltd will manufacture cement at its new plant."), ("Foo Ltd", "Foo Ltd manufactures cement at 14 plants."), ("Fermi Inc", "Fermi Inc. exists to power the artificial intelligence needs of tomorrow."),
    # nothing said of its work
    ("Cytosorbents Corp", "The Company is a publicly traded company located in Princeton, New Jersey."), ("Foo Ltd", "It offers a wide range of products and services."), ("Foo Ltd", "We operate our business through three segments."),
    ("Foo Ltd", "The company provides these in India."),
])
def test_what_does_not_prove_itself_is_never_printed(name, x):
    assert O.why_not(x, name) and O.said(x, name) == "" and W.proved(x, name) == ()


def test_a_cut_line_is_printed_only_where_what_is_left_proves_itself():
    assert W.fits("Voltas sells air conditioners and other cooling products", "Voltas Ltd")
    assert not W.fits("Voltas sells air conditioners, other cooling products and", "Voltas Ltd") and not W.fits("", "Voltas Ltd")


def test_what_follows_a_sentence_on_one_market_is_not_of_the_whole_company():
    got = W.proved("AMD designs processors for computers. For data centers, we offer AI accelerators. We provide networking products.", "Advanced Micro Devices Inc", "AMD")
    assert got and all("network" not in x for x in got)


def test_our_own_fields_say_it_plainly_and_nothing_is_guessed():
    assert W.from_fields("Voltas", ["Consumer Durables", "Household Appliances"], ["Unitary Cooling Products (UCP)", "Electro-Mechanical Projects"]) \
        == "By industry, Voltas is classed under Household Appliances. The largest business it reports is Unitary Cooling Products, then Electro-Mechanical Projects."
    assert W.from_fields("ITC", ["FMCG"], ["FMCG Cigarettes", "FMCG Others"]) == "By industry, ITC is classed under FMCG. The largest business it reports is FMCG Cigarettes."
    assert W.from_fields("Foo", ["Others"], ["Others", "Cement"]) == "" and W.from_fields("Foo") == ""          # the largest has no name: nothing is said to be it
    assert W.from_fields("Foo", ["Miscellaneous"], ["Cement"]) == "Of the businesses Foo reports, the largest is Cement."


def test_an_encyclopedias_words_are_never_given_as_the_companys_own():
    words = "Foo Corp is an American multinational software company headquartered in Austin, Texas. Foo Corp was founded in 1990."
    assert W.own(words, "US", "Foo Corp", "FOO") == ()


def test_every_page_asks_the_one_gate():
    """Decks, guides and workbooks of a theme, a company's deck, and the company's two web pages read the same rule."""
    import inspect

    from app.company_engine.docs.sections import opening
    from app.theme_engine.gates import design
    from app.theme_engine.narrative import blurbs
    assert "W.own(" in inspect.getsource(opening.own_words) and "W.own(" in inspect.getsource(blurbs.candidates)
    assert "own(" in inspect.getsource(W.tidy) and "tidy(" in inspect.getsource(W.said) and "one_sentence.why_not" in inspect.getsource(design)


@pytest.mark.parametrize("slug", ["hospitals", "private-banks", "us-reits"])
def test_every_company_line_of_a_golden_theme_proves_itself(slug):
    from app.theme_engine.narrative import blurbs
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden(slug)
    lines = {s: x for s, x in blurbs.blurbs(model, about).items() if x}
    assert len(lines) >= 10
    for s, x in lines.items():
        assert not O.why_not(x, model.companies[s].company.name, s), (s, x)
