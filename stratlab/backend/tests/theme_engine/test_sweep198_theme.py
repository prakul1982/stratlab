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
