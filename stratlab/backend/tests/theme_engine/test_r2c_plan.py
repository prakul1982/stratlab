"""r2c (release 3 integration): what the engine's serving adds around the model.

- Plan gating: figures read from business updates and document reads (release 3's readers tag them by SourceRef.kind) are shown only on a
  plan with business updates, as v1 gates them (biz_updates._allowed): for any other viewer the model is rebuilt without them, so no
  surface prints or aggregates them (the lens's KPI says "not disclosed").
- The v2 page's words: the companies' stored descriptions and the guide's kept primer reach docs/web.all_three.
- The lens's AI step: a page's build uses kept answers only; names the rules leave are asked behind the page, within budgets.
- Compression: the app's GZip middleware compresses /theme-dive (no second compression here)."""
import sys
from types import SimpleNamespace

from app.theme_engine import hashing, plan_gate, serve, serve_web, store
from app.theme_engine.contracts import FigureValue, Period, Segment, SourceRef, to_json
from app.theme_engine.gates.run import grade
from app.theme_engine.model.build import build_model
from app.theme_engine.pipeline import Built
from tests.theme_engine import r2b_fixtures as F

FREE, BASIC, PRO = {"id": "f", "_plan": "free"}, {"id": "b", "_plan": "basic"}, {"id": "p", "_plan": "pro"}


def with_business(model, kind="business_update"):
    """private-banks with CASA (a lens KPI no stored page gives) filed in four counted banks' business updates, and one bank's segments
    from a business update: the model as release 3's readers would build it."""
    counted = [s for ml in model.layers for s in ml.members][:4]
    comps = {s: mc.company for s, mc in model.companies.items()}
    figs = {s: mc.figures for s, mc in model.companies.items() if mc.figures is not None}
    for i, s in enumerate(counted):
        fv = FigureValue(key="casa", value=38.0 + i, unit="%", state="ok", period=Period(label="Sep 2026", end="2026-09-30", months=3),
                         source=SourceRef(kind=kind, ref="update"))
        figs[s] = figs[s].model_copy(update={"lender": {**figs[s].lender, "casa": fv}})
    comps[counted[0]] = comps[counted[0]].model_copy(update={"segments": [
        Segment(name="Retail banking", share_pct=60.0, source_ref=SourceRef(kind=kind)),
        Segment(name="Treasury", share_pct=40.0, source_ref=SourceRef(kind=kind))]})
    mem = plan_gate.membership_of(model)
    built = build_model(mem, comps, figs, model.header.built_at, claims=model.claims)
    return built.model_copy(update={"header": model.header}), counted


def kpi(model, kid):
    return next(k for k in model.lens.kpi_status[model.lens.family] if k["id"] == kid)


def refs_printed(model):
    from app.theme_engine.docs import web
    from app.theme_engine.gates.consistency import printed
    return {p.ref for sp in web.all_three(model).values() for p in printed(to_json(sp))}


def test_the_plan_rule_is_v1s_business_updates_rule():
    assert not plan_gate.allowed(None) and not plan_gate.allowed({}) and not plan_gate.allowed(FREE)
    assert plan_gate.allowed(BASIC) and plan_gate.allowed(PRO)
    from app import biz_updates
    for p in (FREE, BASIC, PRO):
        assert plan_gate.allowed(p) == bool(biz_updates._allowed(p))


def test_a_viewer_without_business_updates_gets_the_model_without_those_figures_on_every_surface():
    # (changed on purpose, vet, 13 Dec 2026: F.golden now reads the capture's business updates as production does; this test starts from
    # the build before they are read, as it always did)
    base, _ = F.golden("private-banks", business=False)
    full, counted = with_business(base)
    assert plan_gate.has_gated(full) and not plan_gate.has_gated(base)
    assert kpi(full, "casa")["status"] == "populated" and kpi(full, "casa")["n"] == 4
    assert plan_gate.for_viewer(full, True) is full and plan_gate.for_viewer(base, False) is base
    shown = plan_gate.for_viewer(full, False)
    assert not plan_gate.has_gated(shown) and kpi(shown, "casa")["status"] == "not_disclosed" and kpi(shown, "casa")["n"] == 0
    assert all("casa" not in shown.companies[s].figures.lender for s in counted)
    assert shown.companies[counted[0]].company.segments == []
    assert shown.header == full.header
    # the same model as one built with no such figure: nothing else moves
    assert hashing.model_hash(shown) == hashing.model_hash(base)
    # page, deck and guide: the KPI's median is printed for the plan with business updates only
    assert "family:banks:casa:median" in refs_printed(full) and "family:banks:casa:median" not in refs_printed(shown)


def test_document_reads_are_gated_the_same_way_and_the_gated_model_is_built_once_a_model():
    # (changed on purpose, vet, 13 Dec 2026: F.golden now reads the capture's business updates as production does; this test starts from
    # the build before they are read, as it always did)
    base, _ = F.golden("private-banks", business=False)
    full, _ = with_business(base, kind="document_read")
    st = store.Store(store.MemoryBackend())
    a = plan_gate.for_viewer(full, False, st)
    assert kpi(a, "casa")["status"] == "not_disclosed"
    calls = []
    real = plan_gate.without
    try:
        plan_gate.without = lambda *x, **k: calls.append(1) or real(*x, **k)
        b = plan_gate.for_viewer(full, False, st)
    finally:
        plan_gate.without = real
    assert calls == [] and hashing.model_hash(a) == hashing.model_hash(b)
    assert hashing.model_hash(plan_gate.without(base)) == hashing.model_hash(base)      # the rebuild is pure: nothing gated, nothing changed


def v2_setup(monkeypatch, model, src=None):
    built = built_of(model)
    seen = {}

    def fake_build(r, theme, m, dive, st=None, readers=None, asker=None):
        seen["asker"] = asker
        return built
    monkeypatch.setattr(serve, "build", fake_build)
    monkeypatch.setattr(serve, "words_for", lambda *a, **k: ({}, None))
    monkeypatch.setattr(serve_web, "scene_builder", lambda: (lambda ab, cls: SimpleNamespace(to_dict=lambda: {"w": 5.0, "h": 2.0, "items": []})))
    from app.theme_engine.viz import icons                # noqa: F401  (live206: the explainer check reads its icons; loaded first, so
    #                                                       this test passes alone too, not only after another one that loaded it)
    monkeypatch.setitem(sys.modules, "app.theme_engine.layout", None)
    return (src or SimpleNamespace(), None, None), seen


def test_the_v2_dive_and_page_are_the_viewers_plans(monkeypatch):
    base, _ = F.golden("private-banks")
    full, counted = with_business(base)
    readers, _ = v2_setup(monkeypatch, full)
    env = {"THEME_ENGINE_THEMES": "IN:private-banks=v2"}
    m = {"sector": "Private banks"}
    st = store.Store(store.MemoryBackend())
    paid = serve.dive_for("IN", "Private banks", m, {"layers": []}, st, readers, env, profile=BASIC)
    free = serve.dive_for("IN", "Private banks", m, {"layers": []}, st, readers, env, profile=FREE)
    from app.theme_engine.gates.consistency import printed
    assert "engine_plan" not in paid and free["engine_plan"] == "gated"
    assert "family:banks:casa:median" in {p.ref for p in printed(paid["docspec_web"])}
    assert "family:banks:casa:median" not in {p.ref for p in printed(free["docspec_web"])}
    # the decks and guides kept for each are files of their own
    assert serve.deck_key_part("IN", "Private banks", m, free, env)[-1] == "gated"
    assert serve.deck_key_part("IN", "Private banks", m, paid, env)[-1] != "gated"
    # a free viewer never gets the page kept for the paid plan: the last good pages are kept per plan variant
    assert st.get("docspec", serve_web._lkg_key("IN", "private-banks", "gated")) is not None
    assert st.get("docspec", serve_web._lkg_key("IN", "private-banks")) is not None


def test_the_v2_pages_words_are_the_stored_descriptions_and_the_kept_primer(monkeypatch):
    base, _ = F.golden("private-banks")
    sym = next(iter(base.companies))
    src = SimpleNamespace(about=lambda s: {"description": f"{s} takes deposits and lends."} if s == sym else None)
    import app.deckkit.primer as GP          # rm199: moved from app/guide_primer.py
    monkeypatch.setattr(GP, "stored", lambda r, theme, m: {"money_flow": {"actors": []}})
    about, primer = serve.words_for("IN", "Private banks", {}, base, (src, None, None))
    assert about == {sym: {"description": f"{sym} takes deposits and lends."}} and primer == {"money_flow": {"actors": []}}
    from app.theme_engine.docs import web
    got = []
    monkeypatch.setattr(web, "all_three", lambda model, a=None, b=None, p=None: got.append((a, b, p)) or {"web": {}, "analysis": {}, "guide": {}})
    bl = serve_web.doc_builders(about, primer)
    bl["web"](base), bl["guide"](base)
    assert got == [(about, None, primer)]                         # one run for the three documents, with the words and the primer


def test_a_pages_build_asks_no_ai_and_the_names_it_leaves_are_asked_behind_the_page(monkeypatch):
    st = store.Store(store.MemoryBackend())
    a = serve.lens_asker(st)
    assert a.ask is None and a.budget == serve.LENS_BUDGET and a.store is st
    from app.intel import theme_routes
    assert serve.lens_asker(st, live=True).ask is theme_routes._ask
    base, _ = F.golden("private-banks")
    env = {"THEME_ENGINE_THEMES": "IN:private-banks=v2data"}
    shadows = []
    monkeypatch.setattr(serve, "shadow", lambda *a, **k: shadows.append(a[1]))
    readers, seen = v2_setup(monkeypatch, base)

    def leaves(*a, asker=None, **k):
        asker.skipped.append("lens:map")
        seen["asker"] = asker
        return built_of(base)
    monkeypatch.setattr(serve, "build", leaves)
    serve.dive_for("IN", "Private banks", {"sector": "Private banks"}, {"layers": []}, st, readers, env, profile=BASIC)
    assert seen["asker"].ask is None and shadows == []             # a test's or a capture's sources: never asked from here
    live_src = SimpleNamespace(pieces=lambda *a: None)
    serve.dive_for("IN", "Private banks", {"sector": "Private banks"}, {"layers": []}, st, (live_src, None, None), env, profile=BASIC)
    assert shadows == ["Private banks"]


def built_of(model):
    return Built(membership=plan_gate.membership_of(model), companies={s: mc.company for s, mc in model.companies.items()}, figures={},
                 model=model, report=grade([]), model_key=store.Store.key("model", [hashing.model_hash(model)]))


def test_the_dive_goes_out_compressed_by_the_apps_middleware_once():
    from starlette.middleware.gzip import GZipMiddleware
    import app.main as M
    gz = [mw for mw in M.app.user_middleware if mw.cls is GZipMiddleware]
    assert len(gz) == 1 and gz[0].kwargs.get("minimum_size", 500) <= 1000
    for mod in (serve, serve_web):
        src = open(mod.__file__, encoding="utf-8").read()
        assert "gzip" not in src and "zlib" not in src
