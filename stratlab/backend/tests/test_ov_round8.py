"""The engine's review, round 8 and on (30 Dec 2026): what a reader found in more decks, themes and workbooks, each as one rule of the shared engine."""
from types import SimpleNamespace as NS

import pytest

from app.theme_engine.narrative import blurbs as B


# ---------- whose line it is ----------
@pytest.mark.parametrize("text,name,deck,theme", [
    ("Incorporated in 1995, Integrated Industries Ltd is in the business of trading of food products.", "Nurture Well Industries Ltd",
     "Incorporated in 1995, Nurture Well Industries, described under the name Integrated Industries Ltd, is in the business", ""),
    ("Motherson Sumi Systems is engaged primarily in the sale of components.", "Samvardhana Motherson International Ltd",
     "Samvardhana Motherson International, described under the name Motherson Sumi Systems, is engaged", "Samvardhana Motherson International is engaged"),
    ("Amara Raja Batteries Limited (ARBL), the flagship company of the Amara Raja Group, is the technology leader.", "Amara Raja Energy & Mobility Ltd",
     "Amara Raja Energy & Mobility, described under the name Amara Raja Batteries Limited, the flagship", "Amara Raja Energy & Mobility, the flagship company"),
    ("Incorporated in 2019, Ravindra Heights Ltd is in the business of real estate.", "Ravinder Heights Ltd", "Incorporated in 2019, Ravinder Heights is in", "Incorporated in 2019, Ravinder Heights is in"),
])
def test_a_description_under_an_earlier_name_says_so(text, name, deck, theme):
    assert B.under_which_name(text, name, True).startswith(deck)
    got = B.by_todays_name(text, name, True)
    assert got.startswith(theme) if theme else got == text


def test_a_description_under_todays_name_or_of_another_company_stays():
    for text, name in (("Incorporated in 1997, Tata Motors Ltd makes cars.", "Tata Motors Ltd"), ("Tata Motors Group is a global automobile manufacturer.", "Tata Motors Passenger Vehicles Ltd"),
                       ("Epitan Ltd, later renamed Clinuvel in 2006, was a stock company.", "Clinuvel Pharmaceuticals Ltd"), ("IRCTC Ltd is a public company.", "Indian Railway Catering & Tourism Corporation Ltd")):
        assert B.under_which_name(text, name, True) == text
    # a US filing's first sentence may be a subsidiary's
    assert B.under_which_name("Busey Bank is an Illinois state-chartered bank.", "First Busey Corp") == "Busey Bank is an Illinois state-chartered bank."


@pytest.mark.parametrize("line,name,out", [
    ("AESL, part of the Adani portfolio, is a transmission company.", "Adani Energy Solutions Ltd", "Adani Energy Solutions, part of the Adani portfolio, is a transmission company."),
    ("As a technology consulting firm, it specializes in software.", "Saven Technologies Ltd", "As a technology consulting firm, Saven Technologies specializes in software."),
    ("Healthcare organizations today operate in highly complex and regulated environments.", "CareCloud, Inc.", ""),
    ("S&T Bank is a full-service bank.", "S&T Bancorp Inc", "S&T Bank is a full-service bank."),
    ("SS&C's software serves asset managers.", "SS&C Technologies Holdings Inc", "SS&C's software serves asset managers."),
])
def test_a_line_says_whom_it_speaks_of(line, name, out):
    assert B.of_itself(line, name) == out


def test_a_descriptions_marks_and_slips():
    assert "**" not in B.tidy(B.unheaded("It makes food products, ** Bakery Products and other items**. It sells them."))
    assert B.tidy("It is engaged in the manufacturer and sale of components.") == "It is engaged in the manufacture and sale of components."
    assert B.unheaded("Business. Shriram Transport Finance Company Ltd is a lender.").startswith("Shriram Transport")
    assert B.weak("NBT Bancorp's common stock is traded on the New York Stock Exchange.", "NBT Bancorp Inc")


# ---------- measures of the industry ----------
def test_a_measures_unit_is_said_once_and_every_measure_not_stored_is_counted():
    from app.theme_engine.docs.sections import lens as L
    assert [L._measure({"name": n, "unit": u}) for n, u in (("Receivable days", "days"), ("Units sold", "units"), ("Revenue per vehicle", "₹"), ("EBITDA margin", "%"))] == \
        ["Receivable days", "Units sold", "Revenue per vehicle (₹)", "EBITDA margin"]
    assert L.not_disclosed_note(["Units sold", "Export share"], 6).endswith(": Units sold, Export share, and six wider measures.")
    assert L.not_disclosed_note(["Units sold"], 1).endswith(": Units sold and one wider measure.")
    assert L.not_disclosed_note([], 2) == "" and L.not_disclosed_note([]) == ""          # (every main measure found: no line of its own)


def test_the_parts_compared_are_told_by_their_business():
    from app.theme_engine.lens import insights as I
    assert I._of_family("autos") == "of automobile companies" and I._of_family("banks") == "of banks" and I._of_family("") == "compared"


def test_each_finding_on_a_page_is_a_sentence_of_its_own():
    from app.theme_engine.docs import spec as S
    from app.theme_engine.docs.sections import pictures as P
    from app.theme_engine.contracts import DocSection
    ctx = NS(findings_moved=[{"key": "family:autos:ebitda", "text": [{"text": "Leaving out tyres, cars lead"}]}, {"key": "family:x:ebitda", "text": [{"text": "Of the four parts, "}, {"text": "vans lead"}]},
                             {"key": "family:y:ebitda", "text": [{"text": "eClerx leads"}]}])
    out = P.place_findings(ctx, [DocSection(id="economics", kind="economics", blocks=[S.words("w", [{"text": "x"}])])])
    words = [out[0].blocks[-1].rows[0]["spans"]]
    assert "".join(s["text"] for s in words[0]) == "What the figures show: Leaving out tyres, cars lead. Of the four parts, vans lead; eClerx leads."


def test_of_two_parts_one_is_faster_not_fastest():
    from app.theme_engine.docs.sections import depth as D
    assert D._of_two([1, 2], "fastest", "faster") == "faster" and D._of_two([1, 2, 3], "fastest", "faster") == "fastest"


# ---------- charts ----------
def test_panels_of_money_say_their_unit_one_way():
    """Automotive: "600,000" on one panel's axis and "₹5 lakh cr" on the next."""
    from app.theme_engine.viz import multiples as M
    pts = lambda vs: [{"label": f"Mar {2022 + i}", "value": v, "display": f"₹{v / 1e5:.2f} lakh cr"} for i, v in enumerate(vs)]          # noqa: E731
    sc = M.small_multiples([{"name": n, "points": pts(v)} for n, v in (("Cars", (440000, 530000, 560000, 597000, 599000)), ("Parts", (225000, 290000, 330000, 380000, 430000)))] * 3,
                           w=9.1, h=3.6, shared=False, cols=3)
    ticks = [" ".join(i.lines) for i in sc.items if getattr(i, "role", "") == "tick" and not i.lines[0].startswith("Mar")]
    assert ticks and len({"lakh" in t for t in ticks if t != "0"}) == 1, ticks


def test_the_median_margins_card_draws_no_line_of_another_measure():
    from app.theme_engine.docs.sections import overview as O
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden(F.golden_slugs()[0])
    from app.theme_engine.docs.sections.base import Ctx
    tiles = O.kpi_tiles(Ctx(model=model, kind="guide"))
    assert tiles and not any(t.get("series") for t in tiles)


# ---------- company decks ----------
def test_a_cover_prints_the_name_its_titles_print():
    from app import stock_pages
    from app.company_engine import identity
    from app.theme_engine.narrative import text as T
    import inspect
    assert stock_pages.as_written("Aurum Proptech Ltd") == "Aurum PropTech Ltd" and T.short_name("Aurum Proptech Ltd") == "Aurum PropTech"
    assert "as_written(name)" in inspect.getsource(identity)


# ---------- the last decks of the round: US real estate investment trusts, IT services side by side, UltraTech Cement ----------
def _fv(v, key="revenue", period="Dec 2025"):
    from app.theme_engine.contracts import FigureValue
    return FigureValue(key=key, value=v, state="ok" if v is not None else "missing", period=period) if v is not None else None


def test_a_margin_of_one_company_is_not_the_themes():
    """US REITs: "leaving an EBITDA margin of 11.9%", one company's of 196."""
    from types import SimpleNamespace as N

    from app.theme_engine.contracts import Aggregate
    from app.theme_engine.docs import refs
    a = Aggregate(id="theme:ebitda:weighted", metric="ebitda", method="weighted", value=11.9, n=1, of=196, members=["PK"])
    assert refs.thin(N(), a)
    assert not refs.thin(N(), a.model_copy(update={"n": 120, "of": 196}))
    assert not refs.thin(N(), a.model_copy(update={"method": "sum"}))


def test_an_operating_partnership_is_counted_once():
    """Vivmark Residential and ERP Operating Ltd Partnership: $3,093.96 m of revenue each."""
    from types import SimpleNamespace as N

    from app.theme_engine.figures import consolidation as C

    def co(rev, net, cap):
        fig = lambda v: N(value=v, period="Dec 2025", usable=lambda: v is not None)          # noqa: E731
        return N(figures={"revenue": fig(rev), "net": fig(net), "cap": fig(cap), "ebitda": fig(None)})
    figs = {"VMRK": co(3093.96, 36.2, 53244.2), "VRMK": co(3093.96, 37.1, None), "A": co(500.0, 5.0, 10.0), "B": co(500.0, 5.0, None),
            "C": co(812.31, 5.0, 10.0), "D": co(812.31, 25.0, None), "E": co(41.27, 5.0, 10.0), "F": co(41.27, 5.0, None)}
    assert C.same_accounts(set(figs), figs) == {"VRMK": "VMRK"}


def test_a_line_about_the_group_or_with_defined_terms():
    from app.theme_engine.narrative import blurbs as BL
    assert BL.weak("Regency Centers, L.P. is a subsidiary through which Regency Centers Corporation conducts substantially all of its operations.", "Regency Centers Corp")
    assert BL.weak("Medtronic is a company of dedication, honesty, integrity, and service.", "Medtronic plc")
    assert not BL.weak("Acme makes signal integrity chips for data centres.", "Acme Inc")
    assert BL._DEFINED.sub("", 'invests in mortgage-backed securities ("Agency RMBS") on a leveraged basis') == "invests in mortgage-backed securities on a leveraged basis"


def test_a_cut_line_ends_on_a_whole_thought():
    from app.deckkit.text import whole_clause
    assert whole_clause("Building products revenue to rise from about ₹1,000 crore to ₹3,000 crore in a 3-year window", 90) == \
        "Building products revenue to rise from about ₹1,000 crore to ₹3,000 crore"
    assert whole_clause("Just wanted to clarify the phased 22 million tons that you've announced, all of that is likely to get commissioned in FY '28", 80) == \
        "Just wanted to clarify the phased 22 million tons that you've announced"


def test_a_quote_says_something():
    from app.company_engine.docs.sections.management import says_something
    assert not says_something("Atul Daga: '27.") and not says_something("") and not says_something("Yes, sir.")
    assert says_something("Atul Daga: we expect to grow double digit") and says_something("It should cross 40%")


def test_a_fund_is_named_as_it_writes_itself():
    from app.deals import tidy_party
    assert tidy_party("LICI NEW ENDOWMENT PLUS-SECURED FUND") == "LICI New Endowment Plus-Secured Fund"
    assert tidy_party("LICI ULIP-GROWTH FUND") == "LICI ULIP-Growth Fund"
    assert tidy_party("ICICI PRUDENTIAL NIFTY 50 INDEX FUND") == "ICICI Prudential Nifty 50 Index Fund"


def test_a_page_of_one_company_compares_nothing():
    from types import SimpleNamespace as N

    from app.company_engine.compare import doc as CD
    left = []
    cmp = N(omit=lambda sid, why: left.append((sid, why)), short=lambda s: s.title())
    c = lambda v: {"text": str(v), "ref": "x", "value": v}          # noqa: E731
    page = lambda rows: N(id="returns", blocks=[N(kind="table", rows=[{"key": k, "cells": {"co": {"text": k}, "cap": c(5.0), "roe": v}} for k, v in rows])])          # noqa: E731
    one, two = page([("acme", c(17.5)), ("beta", {"text": "Not stored"})]), page([("acme", c(17.5)), ("beta", c(12.0))])
    assert CD.compared(cmp, two) is two and not left
    assert CD.compared(cmp, one) is None and left == [("returns", "only Acme has these figures stored")]


def test_a_column_most_companies_have(monkeypatch):
    """US hotel REITs: "EBITDA margin", four dashes and one figure."""
    from types import SimpleNamespace as N

    from app.theme_engine.docs.sections import pictures as P
    figs = {(s, "net"): 5.0 for s in "ABCDE"} | {("D", "ebitda"): 11.9} | {(s, "roe"): 8.0 for s in "ABC"}
    monkeypatch.setattr(P.D, "fig", lambda m, s, k: figs.get((s, k)))
    assert P.part_keys(N(model=None), list("ABCDE"), False) == ("net", "roe", "cap")


def test_a_worked_measure_says_millions():
    """UltraTech Cement: "Revenue ₹23,295 cr over 38.2 tonnes sold"."""
    import inspect

    from app.company_engine.figures import worked as W
    src = inspect.getsource(W)
    assert '" tonnes sold"' not in src and '" square feet booked"' not in src
