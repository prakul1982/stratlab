"""Release 2 builder B: the tailwinds and risks every document shows (lens/claims.py): one selection, v1's rule (dated first; all when
each list has four or fewer; else as many risks as tailwinds, four at most), a source allowlist (N5), ended schemes left out (N6), the
counts the documents print from the same selection (C4). Run on rule-shaped cases and on every golden theme's map."""
from datetime import date

import pytest

from app.theme_engine.contracts import Claims
from app.theme_engine.docs import refs
from app.theme_engine.lens import claims as CL
from tests.theme_engine import r2b_fixtures as F

DAY = date(2026, 12, 11)


def c(text, dated=False, outlet="Reuters", at="2026-11-01"):
    if dated:
        return {"text": text, "status": "current", "source": {"outlet": outlet, "at": at, "headline": "h", "url": ""}}
    return {"text": text, "status": "general", "source": None}


def test_dated_claims_come_first_and_each_list_keeps_the_maps_order():
    tw = [c("Alpha grows."), c("Beta grows.", True), c("Gamma grows."), c("Delta grows.", True)]
    got, _ = CL.select(Claims(tailwinds=tw, risks=[c("Risk one.")]), DAY)
    assert [x["text"] for x in got] == ["Beta grows.", "Delta grows.", "Alpha grows.", "Gamma grows."]


@pytest.mark.parametrize("n_tw,n_rk,want", [(4, 4, (4, 4)), (3, 1, (3, 1)), (6, 2, (2, 2)), (2, 7, (2, 2)), (6, 0, (4, 0)),
                                            (0, 5, (0, 4)), (5, 5, (4, 4)), (9, 6, (4, 4)), (0, 0, (0, 0))])
def test_all_when_each_list_has_four_or_fewer_else_as_many_risks_as_tailwinds(n_tw, n_rk, want):
    cl = Claims(tailwinds=[c(f"Tailwind {chr(65 + i)} helps.") for i in range(n_tw)], risks=[c(f"Risk {chr(65 + i)} hurts.") for i in range(n_rk)])
    tw, rk = CL.select(cl, DAY)
    assert (len(tw), len(rk)) == want
    s = CL.review(cl, DAY)
    assert CL.balance_problem(tw, rk, s.of) is None
    assert len(s.left_out) == n_tw + n_rk - sum(want)


def test_a_source_off_the_allowlist_is_not_cited_and_the_claim_stays_as_background():
    tw, _ = CL.select(Claims(tailwinds=[c("Demand rises.", True, outlet="LinkedIn"), c("Prices firm.", True, outlet="Mint"),
                                         c("Orders rise.", True, outlet="bfsi.economictimes.indiatimes.com"),
                                         c("A maker's plant opens.", True, outlet="Lam Research Newsroom")]), DAY)
    by = {x["text"]: x for x in tw}
    assert not CL.dated(by["Demand rises."]) and by["Demand rises."]["source_dropped"] == "LinkedIn"
    assert all(CL.dated(by[t]) for t in ("Prices firm.", "Orders rise.", "A maker's plant opens."))


def test_a_claim_naming_an_ended_scheme_is_left_out_from_the_day_it_ended():
    cl = Claims(tailwinds=[c("The FAME II scheme subsidises electric two-wheelers."), c("Demand rises.")])
    tw, _ = CL.select(cl, DAY)
    assert [x["text"] for x in tw] == ["Demand rises."]
    tw_before, _ = CL.select(cl, date(2023, 6, 1))
    assert len(tw_before) == 2
    assert "ended" in CL.review(cl, DAY).left_out[0]["why"]
    assert CL.select(Claims(tailwinds=[c("The incentive was withdrawn last year.")]), DAY) == ([], [])


def test_a_claim_keeps_only_its_sentences_without_figures_and_cut_text_is_left_out():
    tw, _ = CL.select(Claims(tailwinds=[c("Demand rises. Sales grew 12% last year."), c("Sales grew 12%."), c("Exports rise to…")]), DAY)
    assert [x["text"] for x in tw] == ["Demand rises."]


def test_the_counts_the_documents_print_are_the_selections():
    name, model = F.synthetic()[0]
    tw, rk = CL.select(model.claims, CL.day_of(model), model.header.region)
    assert refs.value(model, "claims:tailwinds") == len(tw) and refs.value(model, "claims:risks") == len(rk)
    assert refs.value(model, "claims:dated") == sum(CL.dated(x) for x in tw + rk)
    assert refs.display(model, "claim:tailwinds:0:at") == "2 Oct 2026"        # the dated one first, its date from the model


@pytest.mark.parametrize("slug", F.golden_slugs())
def test_every_golden_maps_claims_follow_the_rule(slug):
    model, _ = F.golden(slug)
    s = CL.for_model(model)
    assert len(s.tailwinds) <= CL.EACH and len(s.risks) <= CL.EACH
    assert CL.balance_problem(s.tailwinds, s.risks, s.of) is None
    for xs in (s.tailwinds, s.risks):
        flags = [CL.dated(x) for x in xs]
        assert flags == sorted(flags, reverse=True)                              # dated first
        for x in xs:
            assert not CL.dated(x) or CL.allowed_source(x["source"])
            assert CL.ended_scheme(x["text"], CL.day_of(model), model.header.region) is None
