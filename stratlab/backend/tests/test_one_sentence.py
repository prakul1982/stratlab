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
        == "Its largest business by revenue is Unitary Cooling Products, then Electro-Mechanical Projects."
    assert W.from_fields("ITC", ["FMCG"], ["FMCG Cigarettes", "FMCG Others"]) == "Its largest business by revenue is FMCG Cigarettes."
    assert W.from_fields("Voltas", ["Consumer Durables", "Household Appliances"]) == "By industry, Voltas is classed under Household Appliances."          # only without them
    assert W.from_fields("Foo", ["Others"], ["Others", "Cement"]) == "" and W.from_fields("Foo") == ""          # the largest has no name: nothing is said to be it
    assert W.from_fields("Foo", ["Miscellaneous"], ["Cement"]) == "Its largest business by revenue is Cement."
    assert W.from_fields("DCM", ["Diversified", "Diversified"], region="IN") == "By industry, DCM is classed under Diversified."
    assert W.from_fields("Garmin", ["Manufacturing", "Search, Detection, Navagation, Guidance, Aeronautical Sys"], region="US").startswith("By industry, Garmin is classed under Search, detection, navigation,")
    assert W.from_fields("BWX", ["Services", "Services-Prepackaged Software"], region="US") == "By industry, BWX is classed under Prepackaged software."
    for x in ("Services-Computer Programming, Data Processing, Etc.", "Services-Miscellaneous Amusement & Recreation", "Retail-Catalog & Mail-Order Houses", "Retail-Retail Stores, NEC",
              "Wholesale-Durable Goods, Not Elsewhere Classified"):
        assert W.from_fields("Foo", [x], region="US") == "", x          # a class name that says nothing to a reader is not printed
    assert W.from_fields("Foo", [], [], "US") == ""          # a deck doesn't say what we lack: Admin lists the company


# true, whole sentences the first form of the rule refused (31 Dec 2026: read among the refused ones of a hundred companies)
@pytest.mark.parametrize("x, name, said", [
    ("Sobha Limited, incorporated in 1995, is a real estate developer engaged in construction of townships.", "Sobha Ltd", "Sobha is a real estate developer engaged in construction of townships."),
    ("Kaiser Aluminum Corporation, a Delaware corporation, manufactures and sells specialty aluminum mill products.", "Kaiser Aluminum Corp", "Kaiser Aluminum manufactures and sells"),
    ("Cerebras Systems Inc., headquartered in Sunnyvale, California, develops semiconductors and supercomputers.", "Cerebras Systems Inc.", "Cerebras Systems develops semiconductors"),
    ("Tenaris S.A., organized in Luxembourg, is a manufacturer and supplier of steel pipes.", "Tenaris SA", "Tenaris is a manufacturer"),
    ("The Company is engaged in manufacturing of rubber chemicals (Source : Annual Report).", "Foo Ltd", "Foo is engaged in manufacturing of rubber chemicals."),
    ("We are a biotechnology company dedicated to developing treatments for rare diseases.", "Foo Inc", "Foo is a biotechnology company dedicated"),
    ("We are a medical device company focused on the development of innovative insulin pumps.", "Foo Inc", "Foo is a medical device company focused"),
    ("It operates in the pharmaceutical formulations segment, with a focus on generic products.", "Foo Ltd", "Foo operates in the pharmaceutical formulations segment"),
    ("Foo is a holding company engaged in the business of insurance underwriting and related services.", "Foo Inc", "Foo is a holding company engaged"),
    ("The company serves vehicle manufacturers and Tier-1 suppliers in India.", "Foo Ltd", "Foo serves vehicle manufacturers"),
])
def test_a_companys_true_words_are_not_refused_for_a_date_a_legal_form_or_a_plain_adjective(x, name, said):
    from app.theme_engine.narrative.text import short_name
    region = "IN" if name.endswith("Ltd") else "US"
    got = W.own(x + " It also exports.", region, name, "FOO", short_name(name))
    assert got and got[0].startswith(said), O.why_not(x, name, "FOO")


@pytest.mark.parametrize("x", [
    "Foo Limited, incorporated in 1995, was a real estate developer in Pune.",                        # history
    "Foo, a subsidiary of Bar Industries, makes pumps and valves for water.",                         # whose it is
    "We are a biotechnology company with the potential to provide unprecedented benefits to patients.",
    "The Company maintains its physical presence via branches consistent with its strategic plan.",
    "Foo operates in three reportable segments, which are described below.",
    "Foo is a holding company, the principal asset of which is units in OpCo.",
    "Foo is a savings and loan holding company and conducts no significant business of its own.",
    "Foo is a Electronic Manufacturing Services company in Noida making lamps.",
])
def test_the_wider_rule_still_refuses_what_is_no_plain_true_line(x):
    assert O.why_not(x, "Foo Ltd", "FOO")


# --- ov r1, 31 Dec 2026: the best-known companies fell to a bare class name though their own filing says it
BOEING = "We are a leading producer of commercial aircraft and offer a family of commercial jetliners designed to meet a broad spectrum of requirements of airlines."


def test_a_filings_true_we_sentence_is_a_quote_where_it_cannot_be_said_by_name():
    got = W.own(BOEING, "US", "Boeing Co", "BA", "Boeing")
    assert got == (f"In its own words: “{BOEING}”",)
    assert not O.why_not(got[0], "Boeing Co", "BA") and not W.OURS.match(got[0])          # the last check reads it as it was read here
    assert O.why_not(got[0].replace(" and offer a family of commercial jetliners", ""), "Boeing Co", "BA")          # one that can be said by name is no quote
    assert O.why_not(got[0].replace("leading", "fastest-growing"), "Boeing Co", "BA") and O.why_not(got[0][:80] + "”", "Boeing Co", "BA")          # nor one that is refused, or cut
    # what can be said by name comes first, and is said so
    assert W.own(BOEING + " We design and manufacture satellites.", "US", "Boeing Co", "BA", "Boeing")[0] == "Boeing designs and manufactures satellites."
    assert O.why_not("We are a leading producer of aircraft and do not conduct any operations in China.", "Boeing Co", "BA")


@pytest.mark.parametrize("x, name, said", [
    ("General Dynamics is a global aerospace and defense company that delivers solutions to our customers.", "General Dynamics Corp", "General Dynamics is a global aerospace and defense company that delivers solutions to its customers."),
    ("The Walt Disney Company, together with the subsidiaries through which businesses are conducted (the Company), is a diversified worldwide entertainment company with operations in three segments: Entertainment, Sports and Experiences.",
     "Walt Disney Co", "Walt Disney is a diversified worldwide entertainment company with operations in three segments: Entertainment, Sports and Experiences."),
    ("Operating in more than 170 countries, HP delivers devices, software and services for printing.", "HP Inc", "HP delivers devices, software and services for printing."),
    ("Newmont Corporation was incorporated in 1921 and is primarily a gold producer with operations in Canada.", "Newmont Corp", "Newmont is primarily a gold producer with operations in Canada."),
    ("In each of our segments, we serve our customers. We make cloud software for retailers.", "Foo Inc", "Foo makes cloud software for retailers."),
])
def test_what_stands_before_or_beside_a_true_line_does_not_refuse_it(x, name, said):
    from app.theme_engine.narrative.text import short_name
    assert W.own(x, "US", name, "", short_name(name))[0] == said


def test_a_count_that_is_not_of_what_the_sentence_names_is_still_refused():
    assert O.why_not("Foo is an entertainment company with operations in four segments: Entertainment, Sports and Experiences.", "Foo Inc")


def test_a_line_naming_only_its_trade_gives_way_to_what_it_makes():
    got = W.own("The company is in the business of specialty chemicals. It manufactures Ethyl Acetate and Acetic Acid.", "IN", "Laxmi Organic Industries Ltd", "LXCHEM", "Laxmi Organic")
    assert got[0] == "Laxmi Organic manufactures Ethyl Acetate and Acetic Acid."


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


def test_the_list_of_every_company_is_built_again_and_only_what_changed_is_read(tmp_path, capsys):
    """tools/company_lines: the list read by hand once; after a change to the rule, only the lines that changed."""
    import json

    from tools import company_lines as L
    cos = {"IN:VOLTAS": {"name": "Voltas Ltd", "text": "Voltas makes air conditioners.", "industry": "Consumer Durables > Household Appliances"},
           "US:GRMN": {"name": "Garmin Ltd", "text": "From its own filings: Annual report (10-K).", "industry": "Search, Detection, Navagation, Guidance, Aeronautical Sys"},
           "US:X": {"name": "United States Steel Corp", "text": "", "industry": ""}}
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    (tmp_path / "c.json").write_text(json.dumps(cos))
    assert L.main(["build", str(tmp_path / "c.json"), str(a)]) == 0
    got = json.loads(a.read_text())
    assert [got[k]["from"] for k in cos] == ["own", "fields", "none"] and [got[k].get("why") for k in cos] == [None, "only the titles of its filings", "no description kept"]
    assert got["US:GRMN"]["line"] == "By industry, Garmin is classed under Search, detection, navigation, guidance, aeronautical systems."
    assert got["US:X"]["line"] == "" and "no line: US:X" in capsys.readouterr().out
    cos["IN:VOLTAS"]["text"] = "Voltas makes air conditioners and refrigerators."
    (tmp_path / "c.json").write_text(json.dumps(cos))
    L.main(["build", str(tmp_path / "c.json"), str(b)])
    capsys.readouterr()
    L.main(["changed", str(a), str(b)])
    out = capsys.readouterr().out
    assert "- Voltas makes air conditioners.\n  + Voltas makes air conditioners and refrigerators." in out and "GRMN" not in out and "1 companies changed" in out


def test_a_company_whose_deck_has_no_line_is_listed_for_admin_and_never_mailed(monkeypatch):
    from app import autofix, db, engine_watch as E
    kept = {}
    monkeypatch.setattr(db, "get_setting", lambda k, *a: kept.get(k))
    monkeypatch.setattr(db, "update_setting", lambda k, fn, *a: kept.__setitem__(k, fn(kept.get(k))))
    E.line_said("US", "X", "Foo Inc", False)
    E.line_said("US", "Y", "Bar Inc", True)
    c = next(x for x in E.checks() if x.id == "engine-no-line")
    assert list(E.no_lines()) == ["US:X"] and "1 company: Foo Inc (X, US)" == c.problem and c.mail is False and isinstance(c, autofix.Check)
    E.line_said("US", "X", "Foo Inc", True)
    assert E.no_lines() == {} and next(x for x in E.checks() if x.id == "engine-no-line").problem is None


def test_a_themes_card_says_the_businesses_reported_and_not_the_industry_its_part_already_says():
    from types import SimpleNamespace as N

    from app.theme_engine.docs.sections import chain
    co = lambda name, segs=(): N(company=N(name=name, industry_path=["Healthcare", "Hospital"], segments=[N(name=g, share_pct=p) for g, p in segs]))          # noqa: E731
    cos = {"A": co("Kovai Medical Ltd"), "B": co("Narayana Labs Ltd", (("Clinics", 30.0), ("Pharmacy", 70.0)))}
    ctx = N(model=N(companies=cos, header=N(region="IN")), lines={}, blurbs={}, entries={"A": {"text": "Kovai Medical runs hospitals in Coimbatore.", "url": "https://en.wikipedia.org/wiki/K"}})
    assert chain.does_line(ctx, "A") == "" and chain.does_line(ctx, "A", entry=True) == "Kovai Medical runs hospitals in Coimbatore."          # only where its address stands with it
    assert chain.does_line(ctx, "B") == "Its largest business by revenue is Pharmacy, then Clinics."
    assert W.OURS.match(chain.does_line(ctx, "B")) and W.OURS.match(W.from_fields("Kovai", ["Hospital"]))


@pytest.mark.parametrize("name, words, said", [
    ("Bank of America Corp", "The Bank of America Corporation is an American multinational bank and financial services holding company headquartered at the Bank of America Corporate Center in Charlotte, North Carolina, with auxiliary headquarters in Manhattan.",
     "Bank of America is an American multinational bank and financial services holding company."),
    ("Bank of Baroda", "Bank of Baroda is an Indian public sector bank headquartered in Vadodara, Gujarat.", "Bank of Baroda is an Indian public sector bank headquartered in Vadodara, Gujarat."),
    ("Tata Steel Limited", "Tata Steel Limited is an Indian multinational steel company headquartered in Mumbai and is part of the Tata Group.", "Tata Steel is an Indian multinational steel company."),
    ("SAP SE", "SAP SE is a German multinational software company based in Walldorf, Baden-Württemberg, that is the world's largest vendor of enterprise software.", "SAP is a German multinational software company."),
    ("Royal Bank of Canada", "The Royal Bank of Canada is a Canadian multinational financial services company and the largest bank in Canada by market capitalization.", "Royal Bank of Canada is a Canadian multinational financial services company."),
    ("Equinix Inc", "Equinix Inc., is an American multinational internet and data center company headquartered in Redwood City, California.", "Equinix is an American multinational internet and data center company headquartered in Redwood City, California."),
    ("Palo Alto Networks Inc", "Palo Alto Networks, Inc. is an American multinational cybersecurity company with headquarters in Santa Clara, California. The company is a partner organization of the World Economic Forum.", "Palo Alto Networks is an American multinational cybersecurity company."),
    ("Alphabet Inc.", "Alphabet Inc. is an American multinational technology conglomerate holding company headquartered in Mountain View, California.", "Alphabet is an American multinational technology conglomerate holding company headquartered in Mountain View, California."),
    # nothing useful is left, or it is another company's: nothing is said
    ("ITC Ltd", "ITC Limited is an Indian conglomerate, headquartered in Kolkata.", None),
    ("Hyundai Motor India Ltd", "Hyundai Motor India Limited (HMIL) is the Indian subsidiary of the South Korean automobile manufacturer Hyundai Motor Company.", None),
    ("Cummins India Limited", "Cummins Inc. is an American multinational corporation that designs diesel engines.", None),
    ("Honeywell International Inc", "Honeywell International Inc. was an American publicly traded automation corporation headquartered in Charlotte.", None),
])
def test_an_encyclopedias_opening_is_said_without_its_seat_its_owner_and_its_rank(name, words, said):
    from app.theme_engine.narrative.text import short_name
    got = W.of_entry({"extract": words, "url": "https://en.wikipedia.org/wiki/X"}, name, "", short_name(name))
    assert (got or {}).get("text") == said and (got is None or got["url"])
    assert W.of_entry({"extract": words}, name) is None          # never without its address


def test_a_banks_legal_opening_gives_way_to_what_it_offers():
    got = W.own("First Foo is a financial holding company headquartered in Denver, Colorado. It provides wealth management services and commercial loans.", "US", "First Foo Inc", "", "First Foo")
    assert got[0] == "First Foo provides wealth management services and commercial loans."
    assert O.why_not("Foo Corporation is a Delaware corporation, a bank holding company (BHC) and a financial holding company.", "Foo Corp")


@pytest.mark.parametrize("name, words", [
    ("Aegon Ltd", "Aegon offers a broad range of solutions to individuals, advisors, and employers."),
    ("Samsara Inc", "Samsara provides an end-to-end solution for operations."),
    ("Docusign Inc", "Docusign offers subscriptions to its products to businesses of all sizes, from global enterprises down to very small businesses."),
    ("Adani Total Gas Limited", "Adani Total Gas is a diversified business conglomerate with a presence across transport, logistics, energy, utilities, materials and metals."),
    ("IDBI Bank Limited", "IDBI Bank is engaged in the business of Monetary intermediation of commercial banks, saving banks, postal savings bank and discount houses."),
    ("Godrej Consumer Products Limited", "Godrej Consumer Products is engaged in a fast moving consumer goods Company, manufacturing and marketing Household and Personal Care products."),
    ("Max Healthcare Institute Limited", "Max Healthcare Institute is primarily engaged in the providing healthcare services through primary care clinics."),
    ("Altius Telecom Infrastructure Trust", "Altius Telecom Infrastructure Trust is now an operator-neutral macro, indoor and small-cell network."),
])
def test_what_the_largest_companies_lines_showed_when_read_as_one_list(name, words):
    assert O.why_not(words, name)


def test_a_conglomerate_that_names_its_own_trade_stays():
    assert not O.why_not("Vedanta Power is a conglomerate that generates power and mines aluminium.", "Vedanta Power Limited")


def test_an_encyclopedias_later_sentence_goes_before_a_bare_technology_company():
    e = {"extract": "NVIDIA Corporation is an American multinational technology company headquartered in Santa Clara, California. It designs graphics processing units (GPUs) and systems on chips for mobile computing.", "url": "https://en.wikipedia.org/wiki/Nvidia"}
    assert W.of_entry(e, "NVIDIA CORP", "NVDA", "NVIDIA")["text"].startswith("NVIDIA designs graphics processing units")


def test_a_digit_of_the_companys_own_name_is_no_figure():
    """Q2 Holdings' own words had its whole deck refused under N1 ("figures in AI text: 2")."""
    from app.theme_engine.narrative import text as T
    f = lambda t, n: T.figures_in(T.without_name(t, n))          # noqa: E731
    assert not f("Q2 Holdings is a leading provider of digital solutions.", "Q2 Holdings, Inc.") and not f("Phillips 66 is an energy company.", "Phillips 66")
    assert not f("F5 delivers application security.", "F5, Inc.") and f("Q2 Holdings serves 450 banks.", "Q2 Holdings, Inc.") and f("Phillips 66 owns 12 refineries.", "Phillips 66")
