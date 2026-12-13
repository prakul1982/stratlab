"""Release 2 builder B: the formatter (docs/fmt.py), the model-id resolver (docs/refs.py), the narrative (narrative/: text checks N1-N4,
slots, blurbs, layer text, headlines, primer v2) and the insights (lens/insights.py). Rule-shaped cases, then invariants on the synthetic
themes and the golden set."""
from datetime import date

import pytest

from app.theme_engine.contracts import Company, LayerDef
from app.theme_engine.docs import fmt, refs
from app.theme_engine.docs.spec import numbers_in
from app.theme_engine.lens import insights as I
from app.theme_engine.narrative import blurbs, headlines as H, layer_text as LT, primer as PR, text as T
from tests.theme_engine import r2b_fixtures as F


# ---------- the formatter ----------
def test_percent_and_times_take_one_decimal_rounding_a_half_up():
    assert fmt.pct(12.25) == "12.3%" and fmt.pct(0.05) == "0.1%" and fmt.times(2.45) == "2.5x" and fmt.chg(3.0) == "+3.0%"
    assert fmt.pct(-4.0) == "−4.0%" and fmt.pct(-0.01) == "0.0%" and fmt.chg(-2.35) == "−2.4%"
    assert fmt.pct(13.0, whole=True) == "13%" and fmt.pct(16.5, whole=True) == "16.5%"


def test_amounts_print_in_crore_lakh_crore_or_dollars_with_no_indian_grouping():
    assert fmt.inr_cr(4512.4) == "₹4,512 cr" and fmt.inr_cr(9.46) == "₹9.5 cr" and fmt.inr_cr(234000) == "₹2.34 lakh cr"
    assert fmt.inr_cr(99999.6) == "₹1.00 lakh cr" and fmt.usd_m(450) == "$450 m" and fmt.usd_m(12345) == "$12.3 bn"
    assert fmt.usd_m(1_234_000) == "$1.23 tn" and fmt.inr_cr(-500) == "−₹500 cr"


def test_dates_periods_and_states_print_as_the_owner_set():
    assert fmt.day("2026-12-11") == "11 Dec 2026" and fmt.month("2026-09-30") == "Sep 2026" and fmt.day(None) == "–"
    assert [fmt.show(5.0, "pct", s) for s in ("not_meaningful", "n.a.", "not_comparable", "unavailable")] == ["n.m.", "n.a.", "n.c.", "–"]
    # f4 round 2 (the coordinator's decision: v2's marks mean what v1's do): the mark is the figure's (figures/marks), printed after its
    # value or state: ‡ a covered gain (n.m.‡ beyond ±100%), † not reconciled, § under check, ◊ unusual and kept; a held "–" keeps its mark
    assert fmt.show(5.0, "pct", "one_off", mark="‡") == "5.0%‡" and fmt.show(5.0, "pct", "check", mark="†") == "5.0%†"
    assert fmt.show(662.7, "pct", "not_meaningful", mark="‡") == "n.m.‡" and fmt.show(None, "amt", "check", mark="§") == "–§"
    assert fmt.show(16.0, "pct", "ok", mark="◊") == "16.0%◊" and fmt.show(5.0, "pct", "one_off") == "5.0%"


def test_no_metric_label_carries_a_digit():
    assert not [k for k, v in fmt.LABEL.items() if any(ch.isdigit() for ch in v.replace("CET1", ""))]


# ---------- the narrative checks ----------
def test_checks_read_english_as_english():
    assert T.placeholder("Brands cannot always pass them on.") is None
    assert T.placeholder("None of its plants is idle.") is None and T.placeholder("none of the above") is None
    assert T.placeholder("Revenue was None") and T.placeholder("It makes …") and T.placeholder("It sells to the")
    assert T.grammar("ASK Automotive is a manufacturer of brakes.") is None and T.grammar("It is an NBFC.") is None
    assert T.grammar("It is a NBFC.") and T.grammar("It is an manufacturer.") and T.grammar("the the end.")
    assert T.grammar("Apollo Hospitals is a chain.", "Hospitals") is None and T.grammar("Hospitals is a big theme.", "Hospitals")
    assert T.figures_in("Sales grew 12% in Sep 2026 under Section 80C") == ["12"] and T.figure_free("Since 1995, in Mar 2026.")


def test_a_slot_fills_from_the_model_and_a_template_with_an_unusable_slot_gives_none():
    _, model = F.synthetic()[0]
    spans = T.fill("{theme} {has} {agg:theme:members:count|company|companies} and {agg:theme:revenue:sum}", model)
    nums = [s for s in spans if s.get("ref")]
    assert [s["ref"] for s in nums] == ["theme:members:count", "theme:revenue:sum"]
    assert all(s["text"] == refs.display(model, s["ref"]) for s in nums)
    assert " companies and " in T.joined(spans)
    assert T.fill("{agg:theme:nothing:median} is missing", model) is None and T.fill("{name:NOPE}", model) is None


# ---------- blurbs ----------
def test_a_blurb_is_the_companys_own_whole_words_with_no_digit_no_other_name_and_no_cut():
    _, model = F.synthetic()[0]
    sym = sorted(model.companies)[0]
    name = model.companies[sym].company.name
    # (changed on purpose, polish, 13 Dec 2026: the line names the company by its printed short name, its legal form left off, as every
    # other place on the page does; it was the filed name)
    assert blurbs.from_words(f"{name} makes speciality chemicals for paints and inks. It was set up in 1995.", name, model) == \
        f"{T.short_name(name)} makes speciality chemicals for paints and inks."
    assert blurbs.from_words(f"{name} makes speciality chemicals for paints, inks and…", name, model) == ""
    assert blurbs.from_words("Vornado Realty is a REIT that owns offices.", name, model) == ""
    assert blurbs.from_words("It also makes dyes.", name, model) == ""
    assert blurbs.from_ai("They make 40% of the dyes sold.", name, model) == ""
    ren = model.model_copy(deep=True)
    ren.companies[sym].company = Company(symbol=sym, region="IN", name=name, former_names=["Oldname Dyestuffs"])
    assert blurbs.from_words("Oldname Dyestuffs makes speciality dyes for textiles.", name, ren) == ""


@pytest.mark.parametrize("slug", ["air-conditioners", "private-banks", "us-reits", "it-services"])
def test_every_golden_blurb_passes_every_narrative_check(slug):
    model, about = F.golden(slug)
    got = blurbs.blurbs(model, about)
    assert sum(1 for v in got.values() if v) >= 0.3 * sum(1 for v in about.values() if v)
    for s, line in got.items():
        if line:
            name = model.companies[s].company.name
            assert not blurbs.problems(line, model, name) and "…" not in line, (s, line)
            assert not any(ch.isdigit() for ch in blurbs._without_name(line, name)), (s, line)


# ---------- layer text and headlines ----------
def test_layer_text_comes_from_the_contract_and_is_figure_free():
    _, model = F.synthetic()[0]
    m = model.model_copy(deep=True)
    d = m.layers[0].def_
    m.layers[0].def_ = LayerDef(id=d.id, name=d.name, family=d.family, definition="Makers of 12 dyes...", includes=["dyes", "pigments"],
                                excludes=["paints"])
    assert LT.what(m, d.id) == "Companies whose business is dyes and pigments."
    assert LT.scope(m, d.id) == "Includes dyes and pigments. Leaves out paints."
    for x in model.layers:
        assert T.figure_free(LT.what(model, x.def_.id)) and not T.placeholder(LT.what(model, x.def_.id))


@pytest.mark.parametrize("i", range(7))
def test_every_section_has_a_whole_headline_and_a_series_headline_names_the_last_point(i):
    _, model = F.synthetic()[i]
    for kind in H.TEMPLATES:
        spans = H.for_section(kind, model, model.layers[0].def_.id)
        text = T.joined(spans)
        assert text and not T.placeholder(text) and "<" not in text, (kind, text)
        assert all(s["text"] == refs.display(model, s["ref"]) for s in spans if s.get("ref"))
        assert not numbers_in("".join(s["text"] for s in spans if not s.get("ref") and "name" not in s and "layer" not in s)), text
    for kind, sid in (("economics", "theme:ebitda:series"), ("quarter", "theme:quarter_sales:series")):
        refs_ = [s["ref"] for s in H.for_section(kind, model) if "@" in s.get("ref", "")]
        if refs_:
            assert refs_[0] == f"{sid}@{H.last_label(model, sid)}"


# ---------- primer v2 ----------
def test_the_primer_keeps_flows_any_to_any_rules_in_force_and_products_by_layer():
    _, model = F.synthetic()[0]
    p = PR.validate(F.primer_for(model), model, date(2026, 12, 11))
    mf = p["money_flow"]
    names = [a["name"] for a in mf["actors"]]
    assert names[0] == "The companies" and mf["any_to_any"]
    assert any(0 not in (f["from"], f["to"]) for f in mf["flows"])
    assert [r["title"] for r in p["rules"]] == ["Competition law", "Standards bureau"]
    assert {d["text"] for d in p["dropped"]} >= {"FAME II scheme", "An old export scheme"}
    assert set(p["parts"]) == {x.def_.id for x in model.layers} and all(len(v["steps"]) == 3 for v in p["parts"].values())
    assert {q["layer"] for q in p["products"]} == {x.def_.id for x in model.layers} and len(p["segments"]) == 2
    kept_v1 = {"money_flow": {"actors": mf["actors"], "flows": mf["flows"]}, "parts": {}}          # a primer v1 kept: flows by index
    assert PR.validate(kept_v1, model, date(2026, 12, 11))["money_flow"]["flows"] == mf["flows"]
    assert PR.validate({"money_flow": {"actors": mf["actors"][:2], "flows": mf["flows"][:1]}}, model) is None


def test_the_primer_prompt_asks_for_any_to_any_flows_products_and_the_day():
    _, model = F.synthetic()[0]
    system, user = PR.prompt(model, date(2026, 12, 11))
    assert "between any two actors" in system and '"products"' in system and "11 December 2026" in system
    assert all(x.def_.name in user for x in model.layers)


# ---------- insights ----------
@pytest.mark.parametrize("src", ["synthetic", "golden"])
def test_a_ranking_stays_within_one_family_and_fills_whole(src):
    models = [m for _, m in F.synthetic()] if src == "synthetic" else [F.golden(s)[0] for s in F.golden_slugs()]
    n = 0
    for model in models:
        for ins in I.insights(model):
            assert T.figure_free(T.SLOT.sub(" ", ins.text)), ins.text
            if ins.kind == "ranking":
                assert len(I.families_of(model, ins)) == 1, (ins.id, I.families_of(model, ins))
            spans = T.fill(ins.text, model)
            if spans:
                n += 1
                assert not T.placeholder(T.joined(spans)) and all(s["text"] == refs.display(model, s["ref"]) for s in spans if s.get("ref"))
    assert n > 10
