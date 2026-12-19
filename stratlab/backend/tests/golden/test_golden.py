"""r1c (theme engine rebuild, release 1, builder C): the golden set in CI (engine plan section 5).

- the set is whole: 21 themes (release 1's 15 and gold6's 6), each with inputs.json.gz (<= 1.5 MB, golden-inputs/1, a dive) and a valid truth.yaml;
- golden-diff: what the engine makes of each frozen theme offline equals its approved snapshot (tests/golden/<slug>/approved.json;
  `make golden-diff` shows a change, `make golden-approve` accepts it: nothing here is a hand-edited string assert);
- the deck reviewer's deterministic pass: each check fires on a page made to break it and stays quiet on a clean one, and on the frozen
  v1 IT services deck and guide it reproduces the v1 review's findings for that theme;
- the owner's read-only capture endpoint is the owner's only."""
import json
import sys

import pytest

from tools import golden, review_deck

THEMES = [t["slug"] for t in golden.themes()]


def test_twenty_one_golden_themes():
    # (changed on purpose, gold6, 12 Dec: release 2 adds 6 themes to release 1's 15, the engine plan's section 5 sets a golden set of 21)
    assert len(THEMES) == 21 and len(set(THEMES)) == 21


def test_the_golden_set_is_whole():
    assert golden.check() == []


@pytest.mark.parametrize("slug", THEMES)
def test_engine_matches_the_approved_snapshot(slug):
    old = golden.approved(slug)
    assert old is not None, f"no approved snapshot: run `make golden-approve THEMES={slug}`"
    new = golden.snapshot(slug)
    assert golden.diff(old, json.loads(json.dumps(new))) == [f"{slug}: no change"], "run `make golden-diff` and approve on purpose"


def test_truth_reads_the_same_without_pyyaml(monkeypatch):
    slug = next(s for s in THEMES if (golden.GOLDEN / s / "truth.yaml").exists())
    with_yaml = golden.truth(slug)
    monkeypatch.setitem(sys.modules, "yaml", None)
    assert golden.truth(slug) == with_yaml
    assert golden.load_truth.__module__ == "tools.golden"


def test_truth_round_trips():
    t = {"theme": "X: y", "region": "IN", "companies": [{"symbol": "A&B", "name": "A \"B\" Ltd", "role": "core", "layer": "Fibre, cable",
                                                          "also": ["One", "Two: three"], "confidence": "high", "n": 3}]}
    p = golden.GOLDEN / "_rt_truth.yaml"
    try:
        p.write_text(golden.dump_truth(t))
        assert golden.load_truth(p) == t
    finally:
        p.unlink()


# ---------- the reviewer ----------

def _pdf(path, pages):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(842, 595))
    for lines in pages:
        y = 560
        for x in lines:
            c.drawString(30, y, x)
            y -= 14
        c.showPage()
    c.save()
    return path


FOOT = ["THEME · THE VALUE CHAIN", "StratLab · stratlab.studio · Theme deep dive", "Not investment advice · 1 / 9"]


def test_each_check_fires_on_a_broken_page_and_not_on_a_clean_one(tmp_path):
    broken = [["Cover", "INDIA (NSE AND BSE) · THEME DEEP DIVE", "Core with figures", "52"],
              ["Layer 1 · Battery, tractor and engine-part makers", "5 companies, revenue ₹100 cr", *FOOT,
               "Promoters' stake +3.3 pts to 51.8% in the quarter to Oct 2026", "kept since 2026-11-08",
               "Description read; no sentence on its work a table can show", "Range", "11.3% to", "36.0%",
               "Distribution and trading", "1", "–", "–", "–", "GTL Ltd 260.3%‡", "₹33,27,500 crore", "Source: LinkedIn post",
               "FAME scheme: supports electric vehicles", "Margins 12.1% 13.4% 15.2%", "Acme Ltd", "13%", "Mar 2026"],
              ["Every company's figures (1 of 1)", "89 core members", *FOOT]]
    clean = [["Cover", "INDIA (NSE AND BSE) · THEME DEEP DIVE", "Core with figures", "52"],
             ["How to read this deck", "What each page shows", *FOOT],
             ["Layer 1 · Room AC brands", "5 companies, revenue ₹100 cr", *FOOT, "in the quarter to Sep 2026 · 30 Sep 2026",
              "Range", "11.3% to 36.0%", "Margins 12.1% 13.4% 15.2%", "Acme Ltd", "13.0%", "Mar 2026"],
             ["Every company's figures (1 of 1)", "52 core members", *FOOT]]
    fill = [f"Filler row {i}: a line of ordinary text that breaks no rule" for i in range(32)]
    clean = [page + fill for page in clean]
    got = review_deck.review(_pdf(tmp_path / "broken_deck.pdf", broken))["findings"]
    codes = {f["code"].split(" ")[0] + " " + f["code"].split(" ")[1] for f in got}
    for want in ("F8 quarter-label", "L7 iso-date", "N3 placeholder-or-truncated", "L3 wrapped-number", "M5 dash-row", "F3 beyond-nm-rule",
                 "L7 number-format", "N5 source-not-allowed", "N6 superseded-scheme", "L7 precision", "C4 count-mismatch", "M10 grab-bag-layer",
                 "L8 required-page"):
        assert want in codes, (want, sorted(codes))
    assert review_deck.review(_pdf(tmp_path / "clean_deck.pdf", clean))["findings"] == []


def test_grades_follow_the_plan():
    F = review_deck.Finding
    assert review_deck.grade([])["grade"] == "A"
    assert review_deck.grade([F("L7 x", "P1", "f", 1, "")] * 2)["grade"] == "B"           # 94
    assert review_deck.grade([F("L7 x", "P1", "f", 1, "")] * 6)["grade"] == "C"           # 82
    assert review_deck.grade([F("F2 x", "P0", "f", 1, "")])["grade"] == "F"


def test_the_reviewer_reproduces_the_v1_review_on_the_frozen_it_services_files():
    d = golden.GOLDEN / "it-services"
    res = review_deck.review(d / "v1_deck.pdf", d / "v1_guide.pdf", golden.truth("it-services"))
    for f in res["findings"]:
        f["file"] = {"v1_deck": "it_service_deck", "v1_guide": "it_service_guide"}[f["file"]]
    rec = golden.recall([{"folder": "rand3", "result": res}])
    mine = [it for it in golden.key() if all(w[0].startswith("it_service") for w in it["where"])]
    missed = {it["id"] for it in rec["missed"]} & {it["id"] for it in mine}
    assert len(mine) >= 15
    assert (len(mine) - len(missed)) / len(mine) >= 0.8, sorted(missed)
    assert res["files"]["v1_deck"]["grade"] == "F"                 # the v1 deck has P0s


# ---------- the capture endpoint ----------

def test_golden_inputs_is_the_owners_only(monkeypatch):
    from fastapi import HTTPException

    from app import admin, golden_inputs
    monkeypatch.setattr(admin, "is_admin", lambda p: False)
    with pytest.raises(HTTPException) as e:
        golden_inputs.golden_inputs("Hospitals", "IN", {"id": "u1", "email": "someone@x.com"})
    assert e.value.status_code == 403
    assert [r.methods for r in golden_inputs.router.routes] == [{"GET"}]


def test_golden_inputs_returns_every_stored_input(monkeypatch):
    from fastapi.responses import JSONResponse

    from app import admin, computed, deepdive, golden_inputs
    from app.deckkit import primer as guide_primer          # rm199: moved from app/guide_primer.py
    from app.intel import routes, sector_metrics, theme_routes
    m = {"sector": "Room ACs", "generated_at": 1, "value_chain": [{"name": "Brands", "companies": [{"ticker": "VOLTAS", "what": "makes ACs"}]}]}
    monkeypatch.setattr(admin, "is_admin", lambda p: True)
    monkeypatch.setattr(theme_routes, "placement_inputs", lambda q, region, profile: JSONResponse(
        {"evidence": {"VOLTAS": "makes ACs", "HINDALCO": None}, "facts": {"VOLTAS": {"industry": "Consumer Durables"}}, "figures": {}}))
    monkeypatch.setattr(routes, "theme_map", lambda profile, region, q: (region, q, {**m, "_library": "Room ACs"},
                                                                       [{"symbol": "VOLTAS", "price": 1300.0, "price_at": "2026-12-11", "market_cap": 43000}]))
    monkeypatch.setattr(theme_routes, "checked", lambda r, theme, m_, wait=False: m_)
    monkeypatch.setattr(theme_routes, "with_descriptions", lambda r, m_, reads=0: m_)
    monkeypatch.setattr(theme_routes, "dive_key", lambda r, theme, m_: ["k"])
    monkeypatch.setattr(computed, "get", lambda kind, key, **kw: {"at": "2026-12-11", "value": {"dive": {"layers": []}}})
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"quarters": {"cols": ["Sep 2026"]}} if s == "VOLTAS" else None)
    monkeypatch.setattr(sector_metrics, "stored", lambda r, s: None)
    monkeypatch.setattr(deepdive, "stored", lambda s: {"business": {"segments": [{"name": "Unitary cooling", "share_pct": 60}]}} if s == "VOLTAS" else None)
    monkeypatch.setattr(guide_primer, "stored", lambda r, theme, m_: {"summary": "x"})
    asked = []
    monkeypatch.setattr(theme_routes, "business_of", lambda r, m_: asked.append((r, m_["sector"])) or {"allowed": True, "layers": [
        {"layer": "Brands", "rows": [{"symbol": "VOLTAS", "metric": "Volume", "value": 1.0}]}], "subs": [], "companies": 1})
    got = golden_inputs.collect("Room ACs", "IN", {"id": "owner"})
    assert got["schema"] == "golden-inputs/1" and got["theme"] == "Room ACs" and got["dive"] == {"layers": []}
    assert sorted(got["page_facts"]) == ["HINDALCO", "VOLTAS"] and got["page_facts"]["HINDALCO"] is None
    assert got["quarters"]["VOLTAS"] == {"cols": ["Sep 2026"]}
    assert got["closes"]["VOLTAS"] == {"price": 1300.0, "date": "2026-12-11", "market_cap": 43000}
    assert got["segments"]["VOLTAS"][0]["share_pct"] == 60 and got["primer"] == {"summary": "x"}
    # design round 2: the whole stored document read (segments and industry measures), as the engine's documents reader reads it
    assert got["documents"]["VOLTAS"] == {"segments": [{"name": "Unitary cooling", "share_pct": 60}]} and got["documents"]["HINDALCO"] is None
    assert got["facts"]["VOLTAS"]["industry"] == "Consumer Durables"
    # int163: the business-update figures as the public route gives them, so an admin capture holds what the public one held
    assert asked == [("IN", "Room ACs")] and got["business"]["layers"][0]["rows"][0]["symbol"] == "VOLTAS"
    assert golden_inputs.collect("Room ACs", "US", {"id": "owner"})["business"] is None and len(asked) == 1


# ---------- int163: an admin capture holds what the public capture held ----------

def test_an_admin_capture_carries_the_public_parts(monkeypatch):
    from tools import golden_capture as C
    asked = []

    def get(base, path, params, tries=30, timeout=900):
        asked.append(path)
        if path == "/research/theme-library/suggest":
            return {"items": [{"name": "Room ACs"}]}
        if path == "/admin/theme-engine/golden-inputs":
            return {"schema": "golden-inputs/1", "source": "admin", "region": "IN", "theme": "Room ACs", "map": {"value_chain": []},
                    "dive": {"layers": [{"layer": "Brands", "companies": [{"symbol": "VOLTAS", "name": "Voltas Ltd", "revenue": 100}]}]},
                    **extra}
        if path == "/research/theme-dive/business":
            return {"allowed": True, "layers": [], "from": "public"}
        if path.startswith("/research/company/IN/"):
            return {"symbol": path.rsplit("/", 1)[1], "name": "Voltas Ltd", "shareholding": {"rows": []}, "news": ["not kept"]}
        return None
    monkeypatch.setattr(C, "get", get)
    t = {"slug": "air-conditioners", "region": "IN", "q": "Room ACs"}
    extra = {"business": {"allowed": True, "layers": [], "from": "admin"}}
    got = C.capture_admin("https://x", t)
    assert got["business"]["from"] == "admin" and "/research/theme-dive/business" not in asked     # the route's own, as stored
    assert got["companies"]["VOLTAS"] == {"symbol": "VOLTAS", "name": "Voltas Ltd", "shareholding": {"rows": []}}
    assert isinstance(got["named"], dict) and got["slug"] == "air-conditioners" and got["source"] == "admin"
    extra = {}                                       # an admin route deployed before int163: the public route's business figures
    assert C.capture_admin("https://x", t)["business"]["from"] == "public"
    extra = {"region": "US"}
    assert C.capture_admin("https://x", {**t, "region": "US"})["business"] is None


def test_an_admin_capture_without_the_public_parts_reads_them_from_its_interim_file():
    for slug in THEMES:
        d = golden.inputs(slug)
        assert all(k in d for k in golden.PUBLIC_PARTS), slug
        if (golden.GOLDEN / slug / golden.INTERIM).exists():
            assert d["source"] == "admin" and d["interim"]["parts"] == list(golden.PUBLIC_PARTS), slug
            assert d["interim"]["captured_at"] < d["captured_at"]          # as old as the public capture it came from
        else:
            assert "interim" not in d, slug


def test_an_admin_captures_interim_company_pages_never_change_its_membership(monkeypatch):
    slug = "automotive"
    with_parts = golden.snapshot(slug)
    monkeypatch.setattr(golden, "interim_parts", lambda s: None)
    assert golden.snapshot(slug) == with_parts
