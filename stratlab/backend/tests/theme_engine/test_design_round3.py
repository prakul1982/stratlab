"""Design round 3 (the coordinator's review of the private banks deck): one chart is one measure (C7); a segment mix or who sells what
needs coverage (D9: three companies and half the revenue; who sells what with three companies, its columns named); a title says whose
figures it cites when they are a subset (D8)."""
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.docs import web
from app.theme_engine.gates import design as D
from app.theme_engine.viz import matrix
from tests.theme_engine import r2b_fixtures as F


def _doc(slug):
    model, about = F.golden(slug)
    return model, web.all_three(model, about)


def test_c7_fires_on_a_chart_that_mixes_measures_and_the_parts_chart_is_one_measure():
    _model, docs = _doc("private-banks")
    d = docs["analysis"]
    eco = next(s for s in d.sections if s.kind == "economics")
    bars = eco.blocks[0]
    assert {it["metric"] for it in bars.meta["layers"]} == {"roa"} and "roa" in bars.title.lower()
    assert S.c7(d) == []
    # an EBITDA margin drawn beside returns on assets (the round-2 page 10) is a C7 P0
    lay = dict(bars.meta["layers"][0])
    lid = lay["key"]
    lay["cells"] = {**lay["cells"], "median": {"text": "34.5%", "ref": f"layer:{lid}:ebitda:median"}}
    bad = bars.model_copy(update={"meta": {**bars.meta, "layers": [lay] + bars.meta["layers"][1:]}})
    d2 = d.model_copy(update={"sections": [eco.model_copy(update={"blocks": [bad]})]})
    got = S.c7(d2)
    assert got and got[0].code == "C7" and got[0].severity == "P0" and "ebitda:median" in got[0].message
    assert S.measure_of("lens:seasonality:Q1") == S.measure_of("lens:seasonality:Q3")
    assert S.measure_of("co:HDFCBANK:kpi:banks:gnpa") == "gnpa" and S.measure_of("layer:x:roa:median#min") == "roa:median"


def test_a_segment_mix_from_one_bank_is_not_drawn_and_d9_fires_if_it_is():
    model, docs = _doc("private-banks")
    d = to_json(docs["analysis"])
    lens = [s for s in d["sections"] if s["kind"] == "sector_lens"]
    blocks = [b for s in lens for b in s["blocks"]]
    mix = next(b for b in blocks if b["id"].endswith("segment_mix"))
    assert not mix["visual"] and "not found for enough companies" in mix["rows"][0]["spans"][0]["text"]
    sells = next(b for b in blocks if b["id"].endswith("who_sells_what"))
    assert not sells["visual"]
    assert not any("Retail banking is the largest segment" in s["headline"] for s in d["sections"])
    assert D.doc_checks(model, {"analysis": d}) == []
    # the round-2 page: a mix of one company's split, and who sells what of one company
    bad = {"kind": "treemap", "id": "lens_segment_mix", "visual": True, "meta": {"family": "banks", "items": []}}
    rows = [{"key": "HDFCBANK", "marks": {}}]
    bad2 = {"kind": "matrix", "id": "lens_who_sells_what", "visual": True, "meta": {"rows": rows, "cols": [{"id": "a", "name": "1"}]}}
    found = D.coverage_findings(model, "analysis:sector_lens", [bad, bad2])
    # (changed on purpose, polish, 13 Dec 2026: D9 also fires on who sells what with a single segment column, as this one has)
    assert [f.code for f in found] == ["D9", "D9", "D9", "D9"]


def test_a_mix_with_coverage_says_whose_split_it_is_when_some_companies_have_none():
    model, docs = _doc("hospitals")
    d = to_json(docs["analysis"])
    sec = next(s for s in d["sections"] if any(b["id"] == "lens_segment_mix" and b["visual"] for b in s["blocks"]))
    mix = next(b for b in sec["blocks"] if b["id"] == "lens_segment_mix")
    a = model.aggregates[f"family:{model.lens.family}:seg:revenue:sum"]
    if a.n < a.of:
        assert any(str(x.get("ref", "")).endswith("#n") for x in mix["meta"]["coverage"])
        head = "".join(x.get("text", "") for x in mix["meta"]["headline_spans"])
        # (changed on purpose, rel225: a share worked out from the parts is said of the part, never of a segment no company reports)
        assert ("with a segment split" if mix["meta"]["basis"] == "reported" else f"of the revenue of {a.n} of {a.of} companies") in head, head


def test_d8_fires_on_a_title_that_generalises_from_a_subset():
    model, docs = _doc("us-reits")
    lid = next(x.def_.id for x in model.layers if x.members and f"layer:{x.def_.id}:ebitda:median" in model.aggregates
               and 0 < model.aggregates[f"layer:{x.def_.id}:ebitda:median"].n < model.aggregates[f"layer:{x.def_.id}:ebitda:median"].of / 2)
    spans = [{"text": "The widest margin is in the part: a median EBITDA margin of "}, {"text": "x", "ref": f"layer:{lid}:ebitda:median"}]
    assert [f.code for f in D.scope_findings(model, "t", spans)] == ["D8"]
    scoped = spans + [{"text": " for the companies that file it"}]
    assert D.scope_findings(model, "t", scoped) == []
    allc = [{"text": "x", "ref": "theme:ebitda:median"}, {"text": " for all the companies counted"}]
    if model.aggregates["theme:ebitda:median"].n < model.aggregates["theme:ebitda:median"].of:
        assert any("says all the companies" in f.message for f in D.scope_findings(model, "t", allc))
    d = {k: to_json(v) for k, v in docs.items()}
    assert not [f for f in D.doc_checks(model, d) if f.code in ("D8", "D9")]


def test_who_sells_what_names_its_columns_when_the_names_are_long():
    rows = [{"name": f"Company {i} Ltd", "cells": {"a": True, "b": i % 2 == 0, "c": True, "d": i % 3 == 0}} for i in range(6)]
    cols = ["Infrastructure, cloud and data centres", "Applications, digital and consulting", "Software products and platforms",
            "Engineering R&D services"]
    sc = matrix.who_sells_what([{**r, "cells": dict(zip(cols, r["cells"].values()))} for r in rows], cols, w=8.0, h=4.0)
    assert sc.meta["heads"] == "heads"
