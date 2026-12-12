"""r1c (theme engine rebuild, release 1, builder C): the golden set in CI (engine plan section 5).

- the set is whole: 15 themes, each with inputs.json.gz (<= 1.5 MB, golden-inputs/1, a dive) and a valid truth.yaml;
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


def test_fifteen_golden_themes():
    assert len(THEMES) == 15 and len(set(THEMES)) == 15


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
