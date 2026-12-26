"""sweep198: every theme of the library (IN and US) built and graded offline from production's stored inputs, read-only. A company page's
headline in the logistics and ports themes said Allcargo Global's revenue "went from ₹5,642 cr in Mar 2024 8m to ₹12,758 cr in Mar 2026":
a part year's months printed as a bare number (C1, P0) and eight months set against twelve. A part year is never the start or the end of
the change a profile's headline states (docs/sections/depth.profile)."""
from __future__ import annotations

from app.theme_engine.docs import spec as S
from app.theme_engine.docs import web
from tests.theme_engine import r2b_fixtures as F


def _with_first_year_part(model, sym: str, label: str = "Mar 2022 8m"):
    """The model with the company's first stored year relabelled a part year (its history and so its ids)."""
    mc = model.companies[sym]
    hist = {k: [fv.model_copy(update={"period": fv.period.model_copy(update={"label": label, "months": 8})}) if i == 0 else fv
                for i, fv in enumerate(v)] for k, v in (mc.figures.history or {}).items()}
    figs = mc.figures.model_copy(update={"history": hist})
    return model.model_copy(update={"companies": {**model.companies, sym: mc.model_copy(update={"figures": figs})}})


def _profile(docs, sym):
    return next(s for s in docs["analysis"].sections if s.id == f"profile:{sym}")


def test_a_profile_headline_never_starts_its_change_at_a_part_year():
    model, about = F.golden("cement")
    m2 = _with_first_year_part(model, "ULTRACEMCO")
    docs = web.all_three(m2, about)
    head = _profile(docs, "ULTRACEMCO").headline_spans
    words = "".join(sp.get("text", "") for sp in head)
    assert "8m" not in words and " went from " in words
    refs_ = [sp["ref"] for sp in head if sp.get("ref", "").startswith("co:ULTRACEMCO:hist:sales:")]
    assert refs_ == ["co:ULTRACEMCO:hist:sales:Mar 2023", "co:ULTRACEMCO:hist:sales:Mar 2026"]
    for kind in ("analysis", "web"):
        assert not [f for f in S.c1(docs[kind], m2) if "profile:ULTRACEMCO" in f.subject], kind


def test_a_profile_with_whole_years_reads_as_before():
    model, about = F.golden("cement")
    head = _profile(web.all_three(model, about), "ULTRACEMCO").headline_spans
    assert [sp["ref"] for sp in head if sp.get("ref", "").startswith("co:ULTRACEMCO:hist:sales:")] == [
        "co:ULTRACEMCO:hist:sales:Mar 2022", "co:ULTRACEMCO:hist:sales:Mar 2026"]


def test_a_company_listed_beside_a_part_is_said_by_its_name_span():
    """US consumer retail: "Listed with it but not counted: ..., 707 Cayman Holdings" printed the name in a plain sentence (C1, P0)."""
    model, about = F.golden("cement")
    lid, sym = "cement-integrated-producers-larger", "GRASIM"
    mc = model.companies[sym]
    m2 = model.model_copy(update={"companies": {**model.companies, sym: mc.model_copy(
        update={"company": mc.company.model_copy(update={"name": "707 Cayman Holdings Inc"})})}})
    docs = web.all_three(m2, about)
    sec = next(s for s in docs["analysis"].sections if s.id == f"layer:{lid}")
    spans = [sp for b in sec.blocks if b.id == f"what:{lid}" for r in b.rows for sp in r["spans"]]
    assert {"text": "707 Cayman Holdings", "name": sym} in spans
    assert "Listed with it but not counted: " in "".join(sp["text"] for sp in spans)
    for kind in ("analysis", "web"):
        assert not [f for f in S.c1(docs[kind], m2) if "707" in f.message], kind


def test_a_part_under_its_floor_has_its_revenue_total_and_says_it_has_no_median():
    """The golden Cement guide drew "Branded cement with specialty products" (J K Cements, Dalmia Bharat, both filing revenue) as "no
    revenue stored". rel236: a part of one or two companies has its total like any other (the largest part of Defence has two), and says
    only that it has no median of its own; a part with no revenue stored still says that (base.size_why)."""
    from app.theme_engine.docs.sections.base import Ctx, size_why
    model, about = F.golden("cement")
    lid = "branded-cement-with-specialty-products"
    ctx = Ctx(model, "analysis")
    assert size_why(ctx, lid) == "" == size_why(ctx, "pan-india-integrated-producers")
    bare = model.model_copy(update={"aggregates": {k: v for k, v in model.aggregates.items() if k != f"layer:{lid}:revenue:sum"}})
    assert size_why(Ctx(bare, "analysis"), lid)
    docs = web.all_three(model, about)
    # (deck241: the web page draws the chain; the deck draws each part's sales, the same total on its own row)
    row = next(p for s in docs["analysis"].sections for b in s.blocks if b.kind == "parts_flow" for p in b.meta["parts"] if p["key"] == lid)
    assert row["cell"]["ref"] == f"layer:{lid}:revenue:sum" and "too few" not in str(row)
    stages = [st for s in docs["web"].sections for b in s.blocks if b.kind == "value_chain" for st in b.meta["stages"]]
    sub = next(st["sub"] for st in stages if st["key"] == lid)
    assert "too few" not in str(sub)
    table = next(b for s in docs["analysis"].sections for b in s.blocks if b.id == "chain_table")
    assert "A part of fewer than three companies has its totals and no median." in table.how_to_read
    assert not S.c1(docs["analysis"], model)
