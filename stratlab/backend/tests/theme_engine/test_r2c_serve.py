"""r2c: serve's v2 mode. Under THEME_ENGINE "v2" (never the default) `/theme-dive` carries the model's web page, {"header", "docspec_web",
"scenes"}, when the documents' gates pass; else the last page that passed; else none, saying why. Every other mode is as it was."""
from app.intel import theme_data as D
from app.theme_engine import pipeline, serve, serve_web, store
from app.theme_engine.contracts import to_json
from tests.test_theme1 import TODAY
from tests.theme_engine.test_r1b_engine import built, theme

ENV = {"THEME_ENGINE_THEMES": "IN:batteries=v2"}
V1 = {"layers": [], "sector": "Batteries", "marker": "v1"}


REAL_BUILDERS = serve_web.doc_builders


def builders(bad=False):
    """Builder B's three documents from the model (docs/web.all_three), or, `bad`, with a figure printed with no model id in the web
    page's first headline (C1, a P0)."""
    real = REAL_BUILDERS()

    def web(model):
        d = to_json(real["web"](model))
        if bad:
            d["sections"][0]["headline_spans"].append({"text": " up 14% on the year"})
        return d
    return {**real, "web": web}


class FakeScene:
    def __init__(self, ab, cls):
        self.ab, self.cls = ab, cls

    def to_dict(self):
        return {"w": serve_web.width_classes()[self.cls], "h": 2.0, "kind": self.ab.kind, "id": self.ab.id, "items": [], "meta": {},
                "title": self.ab.title, "dropped": [], "collisions": [], "overflow": [], "rows": len(self.ab.rows)}


def setup(monkeypatch, docs):
    mem, comps, pages = theme()
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: docs)
    # (changed on purpose, ov252: layout/ was hidden and the scenes were stand-ins here, which made every documents' build crash unseen; a build whose
    # documents can't be made is refused now, so the real layout draws them)
    return mem, comps, (D.Sources(TODAY, facts=pages.get), pages.get, None)


def test_v2_is_the_default_and_its_decks_are_keyed_by_the_model():
    # (changed on purpose, rm199: v2 is the default everywhere; it was a mode never the default)
    assert serve.mode("IN", "batteries", {}) == "v2" and serve.mode("IN", "batteries", {"THEME_ENGINE": "v1"}) == "v2"
    assert serve.mode("IN", "batteries", ENV) == "v2" and serve.mode("IN", "other", {"THEME_ENGINE_THEMES": "IN:other=last_good"}) == "last_good"
    assert serve.deck_key_part("IN", "Batteries", {}, {"engine_key": "k"}, ENV) == ("engine", "v2", "k")


def test_under_v2_the_dive_carries_the_web_page_header_docspec_and_scenes_at_both_widths(monkeypatch):
    mem, comps, readers = setup(monkeypatch, builders())
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert got["engine_mode"] == "v2" and "engine_web_fallback" not in got and got["members"] == 6     # the engine's dive, as under v2data
    assert got["header"]["name"] == "Batteries" and "input_hashes" not in got["header"] and got["header"]["region"] == "IN"
    web = got["docspec_web"]
    assert web["kind"] == "web" and web["counts"]["members"]["text"] == "6" and web["sections"][0]["id"] == "cover"
    visuals = [b["id"] for s in web["sections"] for b in s["blocks"] if b["visual"]]
    assert visuals and sorted(got["scenes"]) == sorted(visuals)                        # every visual block has its scene
    for v in got["scenes"].values():
        assert (v["wide"]["w"], v["narrow"]["w"]) == (12.133, 5.0) and v["wide"]["items"]
    assert got["scenes"]["cover_tiles"]["wide"]["kind"] == "kpi_tiles"
    # the documents' gates ran on all three documents. (changed on purpose, ov252: the real layout is measured now, so the design checks run too and
    # find what a theme of six companies must: one page of the deck and one of the guide 58% full, under the 60% asked, D1; nothing else)
    assert got["web_grade"] == "B" and got["web_counts"] == {"P0": 0, "P1": 2, "P2": 0}


def test_a_page_whose_gates_fail_is_not_served_the_last_page_that_passed_is(monkeypatch):
    # (changed on purpose, rm199: a build whose page has a P0 is not served at all, its engine dive with v1's cards included; the last
    # passing build is served whole, its page with it; with none, the theme's own dive, said "not ready", with no page)
    mem, comps, readers = setup(monkeypatch, builders(bad=True))
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers, ENV)
    assert "docspec_web" not in got and got["engine_fallback"] == "not_ready" and "engine_key" not in got and got["marker"] == "v1"
    st = store.Store(store.MemoryBackend())
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: builders())
    good = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert "engine_web_fallback" not in good and good["docspec_web"] and good["engine_served"] == "new"
    # a new model whose page fails: the last passing build, with its page
    fewer = mem.model_copy(update={"decisions": [d for d in mem.decisions if d.symbol != "PA2"]})
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (fewer, comps))
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: builders(bad=True))
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert got["engine_key"] == good["engine_key"] and got["engine_fallback"] == "last_known_good"
    # (the page is drawn here with the failing builders, so serve_web shows the last page that passed: the good build's own)
    assert got["docspec_web"] == good["docspec_web"] and got["engine_web_fallback"] == "last_known_good"


def test_without_docs_web_or_on_an_error_the_build_is_refused_and_the_last_good_one_stands(monkeypatch):
    # (changed on purpose, ov252, the owner: "a deck offered while graded incomplete": it was served as an engine's dive with no page)
    mem, comps, readers = setup(monkeypatch, {})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers, ENV)
    assert "docspec_web" not in got and got["engine_fallback"] == "not_ready" and got["marker"] == "v1" and "engine_key" not in got

    def boom(model):
        raise RuntimeError("x")
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: {"web": boom})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers, ENV)
    assert "docspec_web" not in got and got["engine_fallback"] == "not_ready" and "engine_key" not in got
    # with a good build kept, that one is served, its page drawn as it was
    st = store.Store(store.MemoryBackend())
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: builders())
    good = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    fewer = mem.model_copy(update={"decisions": [d for d in mem.decisions if d.symbol != "PA2"]})
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (fewer, comps))
    monkeypatch.setattr(serve_web, "doc_builders", lambda *a, **k: {"web": boom})
    got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, st, readers, ENV)
    assert good["engine_served"] == "new" and got["engine_key"] == good["engine_key"] and got["engine_fallback"] == "last_known_good"


def test_the_retired_modes_read_as_v2_and_carry_the_page(monkeypatch):
    # (changed on purpose, rm199: v2data and v1 carried no page; they are retired and read as v2)
    mem, comps, readers = setup(monkeypatch, builders())
    for env in ({"THEME_ENGINE_THEMES": "IN:batteries=v2data"}, {"THEME_ENGINE": "v1"}, {}):
        got = serve.dive_for("IN", "Batteries", {"sector": "Batteries"}, V1, store.Store(store.MemoryBackend()), readers, env)
        assert got["docspec_web"] and got["engine_mode"] == "v2" and got["members"] == 6


def test_scenes_come_only_from_visual_blocks():
    web = {"sections": [{"id": "s", "blocks": [
        {"kind": "share_bars", "id": "a", "visual": True, "meta": {"items": [{"name": "A", "value": 1.0, "cell": {"text": "₹1 cr"}}]}},
        {"kind": "table", "id": "t", "columns": [{"id": "x"}], "rows": [{"key": "A", "cells": {"x": {"text": "1"}}}]},
        {"kind": "text", "id": "w", "rows": [{"key": "w", "spans": [{"text": "Words."}]}]}]}]}
    seen = []
    import pytest
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(serve_web, "scene_builder", lambda: (lambda ab, cls: seen.append((ab.id, cls)) or FakeScene(ab, cls)))
        got = serve_web.scenes_of(web)
    assert set(got) == {"a"} and seen == [("a", "wide"), ("a", "narrow")]
    assert serve_web.scenes_of({"sections": [{"id": "s", "blocks": [web["sections"][0]["blocks"][1]]}]}) == {}   # no visual: A not needed
