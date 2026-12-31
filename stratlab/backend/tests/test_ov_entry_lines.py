"""ov r1 (31 Dec 2026): the largest companies whose encyclopedia entry said what they do in a sentence the gate refused: an entry's opening is read without the asides
that say nothing of the work, or hold a figure or a rank; what is left says less than the sentence did, never more, and still has to prove itself."""
import pytest

from app import one_sentence as O, what_it_does as W


def line(name, extract, title=None, sym=""):
    got = W.of_entry({"url": "https://en.wikipedia.org/wiki/X", "title": title or name, "extract": extract}, name, sym, "")
    return got["text"] if got else ""


@pytest.mark.parametrize("name, title, extract, want", [
    # its name: the letters it goes by, initials filed after the surname, a small first letter, an accent, a stop inside it
    ("GE Aerospace", "GE Aerospace", "General Electric Company is an American aircraft engine supplier that is headquartered in Evendale, Ohio.", "GE Aerospace is an American aircraft engine supplier that is headquartered in Evendale, Ohio."),
    ("Horton D R Inc", "D. R. Horton", "D.R. Horton, Inc. is an American home construction company based in Arlington, Texas.", "is an American home construction company based in Arlington, Texas."),
    ("eBay Inc", "EBay", "eBay Inc. is an American e-commerce company based in San Jose, that allows users to buy items through online marketplaces and websites in 190 markets worldwide.",
     "is an American e-commerce company based in San Jose, that allows users to buy items through online marketplaces and websites."),
    ("Telefonica Brasil S.A.", "Telefônica Brasil", "Telefônica Brasil, trading as Vivo, is a Brazilian telecommunications group, subsidiary of Spanish Telefónica.", "is a Brazilian telecommunications group."),
    ("Yum Brands Inc", "Yum! Brands", "Yum! Brands, Inc. is an American multinational fast food corporation.", "is an American multinational fast food corporation."),
    # an aside on what else it is called
    ("Kimco Realty Corp", "Kimco Realty", "Kimco Realty Corporation – known as Kimco – is a real estate investment trust headquartered in Jericho, New York, that invests in shopping centers.",
     "is a real estate investment trust headquartered in Jericho, New York, that invests in shopping centers."),
    # figures and dates
    ("MetLife Inc", "MetLife", "MetLife, Inc., is the holding corporation for the Metropolitan Life Insurance Company, better known as MetLife, and its affiliates. MetLife is among the largest global "
     "providers of insurance, annuities, and employee benefit programs, with around 90 million customers in over 60 countries.", "is among the largest global providers of insurance, annuities, and employee benefit programs."),
    ("Solventum Corp", "Solventum", "Solventum Corporation is an American health care company that was spun off from 3M on April 1, 2024.", "is an American health care company."),
    # a rank: the largest bank in Chile is a bank in Chile
    ("Banco Santander Chile", "Banco Santander Chile", "Banco Santander-Chile is the largest bank in Chile by loans and deposits.", "is a bank in Chile."),
    ("Expand Energy Corp", "Expand Energy", "Expand Energy Corporation is the largest independent natural gas producer in the U.S., based on net daily production.", "is an independent natural gas producer in the U.S."),
    ("Halliburton Co", "Halliburton", "Halliburton Company is an American multinational corporation and the world's second-largest oil service company, responsible for most of the world's fracking operations.",
     "is an American multinational corporation and an oil service company."),
    # an Indian public sector undertaking is a company the government owns
    ("Oil & Natural Gas Corporation Limited", "Oil and Natural Gas Corporation", "The Oil and Natural Gas Corporation Limited (ONGC) is an Indian central public sector undertaking which is the largest "
     "government-owned oil and gas explorer and producer in the country.", "is a government-owned oil and gas explorer and producer.")])
def test_an_entrys_opening_is_read_without_what_adds_nothing(name, title, extract, want):
    assert line(name, extract, title).endswith(want), line(name, extract, title)


@pytest.mark.parametrize("name, title, extract", [
    # nothing of the work in it, another company's work, a company that was, or a shorter sentence that would be broken
    ("Chubb Ltd", "Chubb Limited", "Chubb Limited is an American–Swiss company incorporated in Zürich and listed on the New York Stock Exchange (NYSE), where it is a component of the S&P 500."),
    ("Shell plc", "Shell corporation", "A shell corporation is a company or corporation with no significant assets or operations."),
    ("Honeywell International Inc", "Honeywell", "Honeywell International Inc. was an American publicly traded, multinational automation corporation headquartered in Charlotte, North Carolina."),
    ("Deepak Fertilisers Ltd", "Deepak Fertilisers", "Deepak Fertilisers Limited is one of India's leading manufacturer of industrial chemicals, mining chemicals and fertilisers."),
    ("Itau Unibanco Holding S.A.", "Itaú Unibanco", "Banco Itaú Unibanco S.A. is a Brazilian financial services company headquartered in São Paulo, Brazil."),
    ("Everpure, Inc.", "Everpure", "Everpure, Inc. is an American publicly traded technology company headquartered in Santa Clara, California, United States.")])
def test_what_does_not_prove_itself_is_still_not_printed(name, title, extract):
    assert line(name, extract, title) == ""


def test_a_names_initials_may_stand_on_either_side_and_belong_to_it():
    assert O.is_name("W. R. Berkley Corporation", "Berkley W R Corp") and O.is_name("D.R. Horton, Inc.", "Horton D R Inc")
    assert not O.is_name("W. R. Grace", "Berkley W R Corp") and not O.is_name("Horton", "Holton D R Inc") and not O.is_name("J. R. Horton", "Horton D R Inc")


def test_a_line_that_names_only_its_seat_gives_way_to_one_on_its_work():
    lines = ["nCino is a global financial technology company headquartered in Wilmington, North Carolina.", "nCino offers its cloud-based banking software."]
    assert W.first(lines) == lines[1] and W.first(lines[:1]) == lines[0]
