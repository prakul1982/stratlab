"""guide201 (owner, 19 Dec: "a proper explanatory thing wherein someone with no knowledge about the sector understands"; "Drawn icons and
simple illustrations of the steps"): the vector icon library, the illustrated step flow and icon cards, the primer's explainer fields and
their checks, the guide's new order, and the gates D21-D23."""
from __future__ import annotations

import copy
import json
import re
from functools import lru_cache

import pytest

from app import computed
from app.deckkit import primer as GP          # int199: rm199 moved guide_primer to deckkit.primer
from app.theme_engine import files
from app.theme_engine.docs import guide
from app.theme_engine.gates import design as D
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.scene import Circle, Line, Poly
from app.theme_engine.narrative import primer as NP
from app.theme_engine.viz import icons as I
from app.theme_engine.viz import illustrate as IL
from tests.theme_engine import guide201_fixtures as G
from tests.theme_engine import r2b_fixtures as F


# ---------- the icon library ----------
def test_every_icon_is_drawn_with_lines_and_shapes_only_and_the_library_is_large_enough():
    assert 60 <= len(I.KEYS) <= 100
    from app.theme_engine.layout.scene import Scene
    for k in I.KEYS:
        sc = Scene(2, 2)
        assert I.draw(sc, k, 1, 1, 0.6), k
        kinds = {type(x) for x in sc.items}
        assert kinds <= {Line, Poly, Circle} and Line in kinds | ({Line} if Poly in kinds or Circle in kinds else set()), k
        # one stroke width across the library
        assert len({round(x.width, 3) for x in sc.items if isinstance(x, Line)}) <= 1, k
        assert "icon_fallbacks" not in sc.meta


def test_aliases_resolve_and_an_unknown_key_is_a_neutral_dot_counted():
    from app.theme_engine.layout.scene import Scene
    assert I.resolve("Quarry") == "mine" and I.resolve("data centre") == "server" and I.resolve("two-wheeler") == "bike"
    assert I.resolve("air_conditioner") == "ac" and I.resolve("unicorn") is None and I.resolve("") is None
    sc = Scene(2, 2)
    assert I.draw(sc, "unicorn", 1, 1, 0.6) is False
    assert sc.meta["icon_fallbacks"] == ["unicorn"]


def test_icons_draw_the_same_in_pdf_pptx_and_svg():
    from app.theme_engine.layout.scene import Scene
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", bg=tk.C["paper"])
    for i, k in enumerate(I.KEYS[:24]):
        I.draw(sc, k, 1 + (i % 12), 1 + i // 12, 0.6)
    for fmt in ("pdf", "pptx"):
        assert len(files.draw([sc], fmt, "icons")) > 1000
    from app.theme_engine.render.svg import SvgRenderer
    svg = "".join(SvgRenderer().document([sc]).parts)
    assert "<circle" in svg and "<image" not in svg and "<img" not in svg          # drawn, never a raster image


# ---------- the pictures ----------
def _steps(n):
    return [{"icon": k, "title": f"Step {chr(65 + i)}", "text": "One plain line about what happens at this step of the work."}
            for i, k in enumerate(("mine", "kiln", "factory", "bag", "truck", "shop", "house")[:n])]


def test_the_step_flow_wraps_into_balanced_rows_and_never_overflows():
    assert IL.step_flow(_steps(7), w=12.13, h=4.9).meta["rows"] == [4, 3]
    assert IL.step_flow(_steps(5), w=12.13, h=4.9).meta["rows"] == [5]
    for n in (4, 5, 6, 7):
        sc = IL.step_flow(_steps(n), w=12.13, h=4.9)
        assert not sc.overflow, (n, sc.overflow)
        assert sum(1 for x in sc.items if getattr(x, "role", "") == "icon_disc") == n
        assert sum(1 for x in sc.items if isinstance(x, Poly) and x.role == "arrow") == n - 1       # an arrow between each two steps
    narrow = IL.step_flow(_steps(6), w=4.5, h=9.0)
    assert narrow.meta["orientation"] == "down" and not narrow.overflow


def test_icon_cards_take_the_largest_size_that_fits_and_never_overflow():
    items = [{"icon": "truck", "title": "Freight", "text": "Moving a heavy product from plant to dealer by road and rail."}] * 5
    for w, h, cols, n in ((12.13, 4.6, 3, 5), (5.9, 4.5, 2, 5), (3.9, 4.6, 1, 4)):
        sc = IL.icon_cards(items[:n], w=w, h=h, cols=cols)
        assert not sc.overflow, (w, sc.overflow)
    few = IL.icon_cards(items[:2], w=12.13, h=4.6, cols=2)
    many = IL.icon_cards(items * 3, w=12.13, h=4.6, cols=5)
    size = lambda sc: max(t.size for t in sc.items if getattr(t, "lines", None) and t.bold)        # noqa: E731
    assert size(few) > size(many) >= 11


# ---------- the primer: the explainer and its checks ----------
def test_primer_version_and_the_prompt_ask_for_the_explainer_with_icon_keys():
    assert GP.PRIMER_VERSION == 4
    p = GP.system_prompt("IN")
    for k in ('"makes"', '"buyers"', '"making"', '"types"', '"good"', '"icon"', "glossary 10-15", "ICON keys"):
        assert k in p, k
    assert all(k in p for k in ("kiln", "compressor", "tower", "server"))
    assert "figure" in GP.parts_prompt("IN", ["making", "checks"]) and '"making"' in GP.parts_prompt("IN", ["making"])
    assert '"making"' not in GP.parts_prompt("IN")


def test_generic_or_repeated_part_steps_are_left_out_and_the_part_said_not_covered():
    m, _ = F.golden("cement")
    raw = copy.deepcopy(G.primer("cement"))
    raw["parts"][1]["steps"] = [{"step": "Buy materials", "line": "They purchase materials."}, {"step": "Make goods", "line": "They make goods."},
                                {"step": "Offer to dealers", "line": "They offer goods to dealers."}]
    raw["parts"][2]["steps"] = copy.deepcopy(raw["parts"][0]["steps"])
    got = NP.validate(raw, m)
    whys = {d["why"] for d in got["dropped"]}
    assert "steps that would fit any business" in whys and "the same steps as another part" in whys
    g = guide.build(m, raw)
    earns = next(s for s in g.sections if s.id == "earns")
    note = earns.blocks[0].excluded_note
    assert "not covered by the industry primer" in note and "Branded cement with specialty products" in note
    # v1's check (the answer as it is kept) leaves them out too, and says why for the second call
    why: dict = {}
    GP.parts_of_answer(raw["parts"], GP.part_names({"value_chain": [{"layer": p["part"]} for p in raw["parts"]]}), [], why)
    assert any("any business" in w for ws in why.values() for w in ws) and any("same steps" in w for ws in why.values() for w in ws)


@pytest.fixture
def store(monkeypatch):
    kept: dict = {}
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **kw: kept.__setitem__((kind, json.dumps(key, default=str)), value) or {})
    monkeypatch.setattr(computed, "get", lambda kind, key, **kw: ({"value": kept[(kind, json.dumps(key, default=str))]}
                                                                    if (kind, json.dumps(key, default=str)) in kept else None))
    return kept


def test_a_primer_missing_explainer_lists_asks_once_more_in_one_call_and_keeps_what_passes(store):
    first = {k: v for k, v in copy.deepcopy(G.CEMENT).items() if k not in ("making", "types")}
    first["glossary"] = first["glossary"][:4]
    again = {"parts": [], "making": G.CEMENT["making"], "types": G.CEMENT["types"], "glossary": G.CEMENT["glossary"]}
    calls = []

    def ask(system, text):
        calls.append((system, text))
        return copy.deepcopy(first if len(calls) == 1 else again)
    m = {"sector": "Cement", "generated_at": 1, "value_chain": [{"layer": p["part"], "companies": []} for p in G.CEMENT["parts"]]}
    p = GP.write("IN", "Cement", m, ask)
    assert len(calls) == 2                                          # bounded: two calls at most
    assert '"making"' in calls[1][0] and '"types"' in calls[1][0] and '"glossary"' in calls[1][0] and '"makes"' not in calls[1][0]
    assert len(p["making"]) == 7 and len(p["types"]) == 5 and len(p["glossary"]) >= GP.GLOSSARY_MIN
    assert {"making", "types", "glossary"} <= set(p["asked_again"])
    assert GP.missing_explainer(p) == []
    full = copy.deepcopy(G.CEMENT)
    store.clear()
    calls.clear()
    first = full
    GP.write("IN", "Cement", m, ask)
    assert len(calls) == 1                                          # nothing missing: no second call


# ---------- the guide ----------
@lru_cache(maxsize=None)
def _doc(slug):
    m, about = F.golden(slug)
    return m, guide.build(m, G.primer(slug), about)


def test_the_guide_explains_first_then_the_numbers():
    _, g = _doc("cement")
    ids = [s.id for s in g.sections]
    assert ids[:8] == ["makes", "making", "types", "costs", "why", "earns", "glossary", "questions"]
    assert ids.index("cover") == 8 and ids.index("lanes") > ids.index("cover")
    # without the explainer (a primer kept before it, or none) the numbers lead, as before
    m, about = F.golden("cement")
    assert [s.id for s in guide.build(m, F.primer_for(m), about).sections][0] == "cover"


def test_the_cement_guide_tells_a_beginner_how_cement_is_made_and_what_moves_it():
    _, g = _doc("cement")
    sec = {s.id: s for s in g.sections}
    steps = sec["making"].blocks[0].meta["steps"]
    assert 4 <= len(steps) <= 7 and [s["icon"] for s in steps][:3] == ["mine", "gear", "kiln"]
    assert all(I.known(s["icon"]) for s in steps)
    types = [it["title"]["text"] for it in sec["types"].blocks[0].meta["items"]]
    assert any("OPC" in t for t in types) and any("PPC" in t for t in types) and any("slag" in t for t in types)
    assert [b.id for b in sec["costs"].blocks] == ["costs_bridge", "costs"]
    assert sec["costs"].title == "Where each rupee of revenue goes"
    # (changed on purpose, deck241: the steps of the bridge are the cuts of a note of a hundred)
    cuts = sec["costs"].blocks[0].meta["cuts"]
    assert [c["name"] for c in cuts][-1] == "Profit kept" and [c["cell"]["ref"] for c in cuts] == [
        "pic:of100:bridge_costs", "pic:of100:bridge_below", "pic:of100:bridge_net"]
    assert 3 <= len(sec["why"].blocks[0].meta["items"]) <= 5
    words = sec["glossary"].blocks[0].meta["items"]
    assert 10 <= len(words) <= 15
    qs = sec["questions"].blocks[0].meta["items"]
    assert len(qs) == 5 and all("What good looks like" in json.dumps(q["text"]) for q in qs)
    # a layer split by market value is one business: drawn once, never "not covered"
    parts = [p["name"] for p in sec["earns"].blocks[0].meta["parts"]]
    assert "Cement integrated producers" in parts and not any("(larger)" in p or "(smaller)" in p for p in parts)
    assert not sec["earns"].blocks[0].excluded_note


def test_the_ac_guide_names_split_window_vrf_and_hvac_and_draws_the_path_to_the_home():
    _, g = _doc("air-conditioners")
    sec = {s.id: s for s in g.sections}
    types = " ".join(it["title"]["text"] for it in sec["types"].blocks[0].meta["items"])
    for t in ("Split AC", "Window AC", "VRF", "HVAC"):
        assert t in types
    icons = [s["icon"] for s in sec["making"].blocks[0].meta["steps"]]
    assert icons[0] == "compressor" and icons[-1] == "house" and "helmet" in icons


@pytest.mark.parametrize("slug", ["cement", "air-conditioners", "private-banks"])
def test_the_explainer_states_no_figure_of_its_own_and_passes_the_explainer_gates(slug):
    m, g = _doc(slug)
    from app.theme_engine.contracts import to_json
    d = to_json(g)
    assert not D.explainer_findings("guide", d)
    for s in d["sections"][:8]:
        for b in s["blocks"]:
            for it in (b["meta"].get("items") or []) + (b["meta"].get("steps") or []):
                for k in ("title", "text"):
                    v = it.get(k)
                    if isinstance(v, dict) and v.get("ai"):
                        assert not re.search(r"\d", v["text"]), v["text"]


def test_the_gates_count_icon_fallbacks_generic_steps_and_a_short_glossary():
    m, _ = F.golden("cement")
    raw = copy.deepcopy(G.primer("cement"))
    raw["makes"][0]["icon"] = "unicorn"
    raw["glossary"] = raw["glossary"][:6]
    from app.theme_engine.contracts import to_json
    d = to_json(guide.build(m, raw))
    codes = [(f.code, f.severity) for f in D.explainer_findings("guide", d)]
    assert ("D21", "P2") in codes and ("D23", "P2") in codes
    # a spec with one generic chain given to two parts (as a primer kept before the check would): D22
    for s in d["sections"]:
        if s["id"] == "earns":
            for p in s["blocks"][0]["meta"]["parts"][:2]:
                p["steps"] = [{"title": {"text": t}, "text": {"text": "x"}} for t in ("Buy materials", "Make goods", "Offer to dealers")]
    assert ("D22", "P1") in [(f.code, f.severity) for f in D.explainer_findings("guide", d)]


def test_the_lenders_cost_lines_are_a_flow_when_the_model_has_no_bridge():
    _, g = _doc("private-banks")
    sec = {s.id: s for s in g.sections}
    b = sec["costs"].blocks[0]
    assert b.kind == "nodes" and len(b.meta["steps"]) == 4 and "named without a number" in b.how_to_read
