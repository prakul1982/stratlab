"""r2c: serve's v2 mode. Under THEME_ENGINE "v2" (never the default) `/theme-dive` carries the model's web page, {"header", "docspec_web",
"scenes"}, when the documents' gates pass; else the last page that passed; else none, saying why. Every other mode is as it was."""
from app.intel import theme_data as D
from app.theme_engine import pipeline, serve, serve_web, store
from app.theme_engine.contracts import ThemeModel
from tests.test_theme1 import TODAY
from tests.theme_engine.test_r1b_engine import built, theme

ENV = {"THEME_ENGINE_THEMES": "IN:batteries=v2"}
V1 = {"layers": [], "sector": "Batteries", "marker": "v1"}


def web_builder(bad=False):
    """A web DocSpec from the model that prints no figure of its own (so it passes whichever resolver the build has), or, `bad`, one that
    prints a figure with no model id (C1, a P0)."""
    def build(model: ThemeModel) -> dict:
        n = len({s for ml in model.layers for s in ml.members})
        spans = [{"text": "Every layer, side by side"}] + ([{"text": " at 14% growth"}] if bad else [])
        return {"kind": "web", "theme_id": model.header.theme_id, "header": {"name": model.header.name}, "counts": {"members": n},
                "sections": [{"id": "cover", "kind": "cover", "title": model.header.name, "headline_spans": spans,
                              "blocks": [{"kind": "share_bars", "id": "cover-bars", "visual": True, "title": "Revenue share",
                                          "meta": {"args": {"items": [{"name": "A", "value": 1.0}]}, "h": 2.5}},
                                         {"kind": "text", "id": "cover-text", "rows": [{"spans": [{"text": "How the parts fit."}]}]}]}]}
    return build


class FakeScene:
    def __init__(self, **kw):
        self.kw = kw

    def to_dict(self):
        return {"w": self.kw["w"], "h": self.kw["h"], "kind": "share_bars", "id": self.kw["vid"], "items": [], "meta": {},
                "title": self.kw["title"], "dropped": [], "collisions": [], "overflow": []}


def setup(monkeypatch, builders):
    mem, comps, pages = theme()
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    monkeypatch.setattr(serve_web, "doc_builders", lambda: builders)
    monkeypatch.setattr(serve_web, "visual_of", lambda b: (lambda **kw: FakeScene(**kw)) if b.get("kind") == "share_bars" else None)
    monkeypatch.setitem(__import__("sys").modules, "app.theme_engine.layout", None)       # the L checks are builder A's (test_r2c_gates)
    return mem, comps, (D.Sources(TODAY, facts=pages.get), pages.get, None)


def test_v2_is_a_mode_never_the_default_and_its_decks_are_keyed_like_v2data():
    assert serve.mode("IN", "batteries", {}) == "v1" and serve.mode("IN", "batteries", {"THEME_ENGINE": "v2"}) == "v2"
    assert serve.mode("IN", "batteries", ENV) == "v2" and serve.mode("IN", "other", ENV) == "v1"
    assert serve.deck_key_part("IN", "Batteries", {}, {"engine_key": "k"}, ENV) == ("engine", "v2", "k")


def test_under_v2_the_dive_carries_the_web_page_header_docspec_and_scenes_at_both_widths(monkeypatch):
    mem, comps, readers = setup(monkeypatch, {"web": web_builder()})
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert got["engine_mode"] == "v2" and "engine_web_fallback" not in got and got["members"] == 6     # the engine's dive, as under v2data
    assert got["header"]["name"] == "Batteries" and "input_hashes" not in got["header"] and got["header"]["region"] == "IN"
    assert got["docspec_web"]["kind"] == "web" and got["docspec_web"]["counts"] == {"members": 6}
    assert set(got["scenes"]) == {"cover-bars"} and set(got["scenes"]["cover-bars"]) == {"wide", "narrow"}
    wide, narrow = got["scenes"]["cover-bars"]["wide"], got["scenes"]["cover-bars"]["narrow"]
    assert (wide["w"], narrow["w"], wide["h"], wide["title"]) == (12.133, 5.0, 2.5, "Revenue share")
    assert got["web_grade"] in ("A", "incomplete") and got["web_counts"]["P0"] == 0


def test_a_page_whose_gates_fail_is_not_served_the_last_page_that_passed_is(monkeypatch):
    mem, comps, readers = setup(monkeypatch, {"web": web_builder(bad=True)})
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert "docspec_web" not in got and got["engine_web_fallback"] == "gates" and got["web_grade"] == "F" and got["web_counts"]["P0"] == 1
    assert got["members"] == 6                                     # the engine's dive is still served (the page shows its v1 cards)
    monkeypatch.setattr(serve_web, "doc_builders", lambda: {"web": web_builder()})
    good = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert "engine_web_fallback" not in good
    monkeypatch.setattr(serve_web, "doc_builders", lambda: {"web": web_builder(bad=True)})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert got["engine_web_fallback"] == "last_known_good" and got["docspec_web"] == good["docspec_web"] and got["web_grade"] == "F"


def test_without_docs_web_or_on_an_error_the_engines_dive_is_served_without_a_page(monkeypatch):
    mem, comps, readers = setup(monkeypatch, {})
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert "docspec_web" not in got and got["engine_web_fallback"] == "not_ready" and got["members"] == 6

    def boom(model):
        raise RuntimeError("x")
    monkeypatch.setattr(serve_web, "doc_builders", lambda: {"web": boom})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers, ENV)
    assert "docspec_web" not in got and got["engine_web_fallback"] == "error" and got["members"] == 6


def test_v2data_and_v1_never_carry_a_page(monkeypatch):
    mem, comps, readers = setup(monkeypatch, {"web": web_builder()})
    called = []
    monkeypatch.setattr(serve_web, "with_page", lambda *a, **k: called.append(1) or {})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers,
                         {"THEME_ENGINE_THEMES": "IN:batteries=v2data"})
    assert "docspec_web" not in got and "engine_mode" not in got and got["members"] == 6
    assert serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, None, readers, {}) is V1
    assert called == []


def test_scenes_come_only_from_visual_blocks_with_data_and_a_known_visual(monkeypatch):
    monkeypatch.setattr(serve_web, "visual_of", lambda b: (lambda **kw: FakeScene(**kw)) if b.get("kind") == "share_bars" else None)
    web = {"sections": [{"id": "s", "blocks": [
        {"kind": "share_bars", "id": "a", "visual": True, "meta": {"args": {"items": []}}, "how_to_read": "Read it so."},
        {"kind": "share_bars", "id": "b", "visual": True, "meta": {}},                    # no data: its rows are shown instead
        {"kind": "share_bars", "id": "c", "meta": {"args": {"items": []}}},              # not a visual
        {"kind": "matrix", "id": "d", "visual": True, "meta": {"args": {}}}]}]}           # no visual draws it yet
    got = serve_web.scenes_of(web)
    assert set(got) == {"a"} and got["a"]["wide"]["h"] == serve_web.DEFAULT_H
    assert serve_web.VISUALS["money_flow"] == ("flow", "money_flow")
