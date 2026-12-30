"""cdeck1b (company plan phase 1, builder B): the company deck's DocSpec, its pages and words, and its gates, on hand-made models.

- phase 1's pages, picture-first: a lead visual on every page but the appendix; a page with nothing to show is left out and named on the
  method page; a lender's pages 7-9 wait for their own variants;
- the industry's own measures are always on the deck of a company whose family has them (the owner's ask): the measures the model holds
  with their latest value, period and family median, and the others named "Not disclosed";
- every printed number names its id and reproduces it (C1); the reused C, L, D and N checks and S1-S4 pass on every test model with
  grade B or better; each S code fails on a deck made to fail it;
- the same model gives the same DocSpec (build A, B, A: A byte-identical) and a build stays within its memory budget."""
import json
import tracemalloc

import pytest

from app.company_engine.docs import deck
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections import lens as L
from app.company_engine.gates import advice, run
from app.company_engine.narrative import headlines as H
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from tests.company_engine import fake_company as F

MODELS = {"cement": F.cement, "bank": F.bank, "thin": F.thin, "hospital": F.hospital, "bank_measures": F.bank_with_measures}
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}


def kinds(spec) -> list[str]:
    return [s.kind for s in spec.sections]


def section(spec, kind):
    return next((s for s in spec.sections if s.kind == kind), None)


def tiles(sec) -> dict:
    b = next(b for b in sec.blocks if b.kind == "kpi_tiles")
    return {t["label"]: t for t in b.meta["tiles"]}


def text_of(c) -> str:
    return "".join(x.get("text", "") for x in c) if isinstance(c, list) else str((c or {}).get("text") or "")


@pytest.mark.parametrize("name", sorted(MODELS))
def test_every_page_leads_with_a_picture_and_the_order_is_phase_ones(name):
    spec = deck.build(MODELS[name]())
    ks = kinds(spec)
    assert ks[:3] == ["cover", "findings", "business"] and ks[-2:] == ["method", "appendix"]
    for s in spec.sections:
        if s.kind != "appendix":
            assert s.blocks and s.blocks[0].visual, s.id
    assert S.lead_visuals(spec) == []


def test_a_lenders_pages_seven_to_nine_wait_and_it_is_never_shown_ebitda_or_a_cash_cycle():
    spec = deck.build(F.bank())
    assert not {"cash", "working_capital", "balance"} & set(kinds(spec))
    assert {"cash", "working_capital", "balance"} <= {o["id"] for o in spec.omitted}
    refs = {r for _w, _t, r, _ in S.printed(spec) if r}
    assert not [r for r in refs if any(k in r for k in ("ebitda", ":ccc", "debt_equity", "receivable_days", "inventory_days"))], refs
    method = section(spec, "method")
    gaps = next(b for b in method.blocks if b.id == "gaps")
    said = " ".join(text_of(c) for row in gaps.rows for c in row["cells"].values())
    assert "Profit into cash" in said and "are not part of this deck yet" in said          # (changed on purpose, ov252: "a later release" is our own plan, not a reader's words)


def test_the_industrys_own_measures_are_on_a_hospitals_deck_with_what_is_not_disclosed_named():
    spec = deck.build(F.hospital())
    sec = section(spec, "lens")
    assert sec is not None and kinds(spec).index("lens") == 3
    t = tiles(sec)
    # (changed on purpose, deep206web: a unit its name already says is not said again: "Operational beds", not "Operational beds (beds)")
    assert set(t) == {"ARPOB (₹ a day)", "Bed occupancy", "Operational beds"}
    assert t["Bed occupancy"]["value"]["ref"] == "kpi:occupancy@Sep 2026" and t["Bed occupancy"]["value"]["text"] == "69.0%"
    assert any(c.get("ref") == "kpi:occupancy:median" for c in t["Bed occupancy"]["sub"])
    assert len(t["ARPOB (₹ a day)"]["series"]) == 6
    missing = next(b for b in sec.blocks if b.id == "lens_missing")
    assert "Average length of stay" in text_of(missing.rows[0]["spans"])
    lines = next(b for b in sec.blocks if b.id == "lens_lines")
    assert {g["key"] for g in lines.meta["groups"]} == {"arpob", "occupancy"}
    table = next(b for b in sec.blocks if b.id == "lens_table")
    # owner, 16 Dec (lens174): the appendix table lists every hospitals measure the lens names (not only the first four), each with its
    # value or why it has none
    from app.company_engine.docs.sections import lens as L
    every = {m["id"] for m in L.family_measures("hospitals")}
    assert {"arpob", "occupancy", "beds_op", "alos"} <= every and len(every) > 4
    assert table.meta.get("appendix") and {r["key"] for r in table.rows} == every
    assert [r["cells"]["latest"]["text"] for r in table.rows if r["key"] == "alos"] == ["Not found"]
    head = "".join(x["text"] for x in sec.headline_spans)
    assert head.startswith("ARPOB was ") and "against a family median of" in head


def test_a_bank_gets_casa_and_gross_npa_and_the_rest_of_its_measures_named():
    sec = section(deck.build(F.bank_with_measures()), "lens")
    t = tiles(sec)
    assert set(t) == {"CASA ratio", "Gross NPA"}
    missing = text_of(next(b for b in sec.blocks if b.id == "lens_missing").rows[0]["spans"])
    for name in ("Net interest margin", "Net NPA", "CET1"):
        assert name.split()[0] in missing, missing


def test_a_company_with_no_measure_read_has_its_industrys_page_left_out_and_said():
    # (changed on purpose, R211: a page of measures with no figure says nothing; it is left out and the method page names them)
    spec = deck.build(F.cement())
    assert "lens" not in kinds(spec)
    assert any(o["id"] == "lens" and "tonne" in o["why"] for o in spec.omitted)


def test_no_industry_page_when_the_family_is_not_known():
    m = F.cement()
    m = m.model_copy(update={"header": m.header.model_copy(update={"family": ""}), "lens": m.lens.model_copy(update={"family": ""})})
    spec = deck.build(m)
    assert "lens" not in kinds(spec) and "lens" in {o["id"] for o in spec.omitted}


def test_a_thin_company_drops_what_it_cannot_show_and_says_so():
    spec = deck.build(F.thin())
    assert "peers" not in kinds(spec) and "events" not in kinds(spec) and "ownership" not in kinds(spec)
    left = {o["id"] for o in spec.omitted}
    assert {"peers", "events", "ownership"} <= left


@pytest.mark.parametrize("name", sorted(MODELS))
def test_every_printed_number_names_its_id_and_reproduces_it(name):
    m = MODELS[name]()
    spec = deck.build(m)
    assert S.c1(spec, m, R) == []
    for _w, text, ref, _d in S.printed(spec):
        if ref and ref != "name:":
            assert R.display(m, ref) == text, (ref, text)


@pytest.mark.parametrize("name", sorted(MODELS))
def test_the_gates_pass_with_no_p0_and_grade_b_or_better(name):
    m = MODELS[name]()
    r = run.docs(m, deck.build(m))
    assert r.counts["P0"] == 0, [f for f in r.findings if f.severity == "P0"]
    assert RANK[r.grade] >= RANK["B"], (r.grade, r.score, [(f.code, f.subject) for f in r.findings])
    assert not r.incomplete


def test_the_whole_gate_adds_the_models_report_and_says_a_missing_one():
    from types import SimpleNamespace

    from app.theme_engine.contracts import GateReport
    m = F.cement()
    ok = run.whole(SimpleNamespace(model=m, report=GateReport(stage="model", grade="A", score=100, passed=True), model_key="k"))
    assert ok.grade in ("A", "B") and ok.counts["P0"] == 0
    none = run.whole(SimpleNamespace(model=m, report=None, model_key="k"))
    assert none.grade == "incomplete" and any("K checks" in n for n in none.incomplete)


# ---------- S1-S4 ----------
def _spec_json(m=None):
    return to_json(deck.build(m or F.cement()))


def test_s1_banned_and_recommendation_words_in_our_words_or_ais_fail():
    js = _spec_json()
    js["sections"][2]["blocks"][0]["title"] = "Where the sales went: a buy at this price"
    got = advice.s1(js)
    assert [(f.code, f.severity) for f in got] == [("S1", "P0")] and "buy" in got[0].message
    js = _spec_json()
    js["sections"][0]["blocks"][1]["rows"][0]["cells"]["text"] = {"text": "A red flag company with suspicious books.", "ai": True}
    assert {w for f in advice.s1(js) for w in ("red flag", "suspicious") if w in f.message} == {"red flag", "suspicious"}
    js = _spec_json()                       # another's words (a filing's title) are printed as they are
    ev = next(s for s in js["sections"] if s["kind"] == "events")
    card = next(b for b in ev["blocks"] if b["kind"] == "event_line")["meta"]["items"][0]      # (rel247: the deck draws the same filings on a dated line)
    mark = next(b for b in ev["blocks"] if b["kind"] == "dated_line")["meta"]["rows"][0]
    assert mark["name"]["outlet"] == "filing"
    card["kind"] = mark["text"] = {"text": "Intimation of buy-back of shares", "outlet": "filing"}
    assert advice.s1(js) == []


def test_s1_words_are_whole_words():
    assert advice.banned_in("Buyback of shares and a sell-off in the sector") == []
    assert advice.banned_in("Builders buy cement") == ["buy"]
    assert advice.banned_in("its fair  value and a Red-Flag") == ["fair value", "red flag"]


def test_s2_a_valuation_page_speaking_of_a_value_of_its_own_fails():
    js = _spec_json()
    peers = next(s for s in js["sections"] if s["kind"] == "peers")
    peers["blocks"][0]["how_to_read"] = "The dots show the upside to fair value."
    got = advice.s2(js)
    assert got and all(f.code == "S2" and f.severity == "P0" for f in got) and "upside" in got[0].message


def test_s3_the_disclaimer_and_ai_line_on_the_cover_and_the_method_page():
    js = _spec_json()
    assert advice.s3(js) == []
    for s in js["sections"]:
        if s["kind"] == "method":
            s["blocks"][1]["rows"] = [r for r in s["blocks"][1]["rows"] if r["key"] not in ("ai", "disclaimer")]
    got = advice.s3(js)
    assert sorted(f.message for f in got) == ["the AI-use line is not on the method page", "the disclaimer is not on the method page"]
    js["sections"] = [s for s in js["sections"] if s["kind"] != "cover"]
    assert any(f.subject == "company:cover" for f in advice.s3(js))


def test_s4_a_price_or_multiple_without_its_date_fails():
    js = _spec_json()
    assert advice.s4(js) == []
    peers = next(s for s in js["sections"] if s["kind"] == "peers")
    peers["headline_spans"] = [{"text": "The company and its peers"}]
    # (changed on purpose, deck241: the title with the date is also the one of the peers' table, on the page behind the picture)
    for b in peers["blocks"]:
        b["meta"].pop("web_headline", None)
        b["meta"].pop("headline_spans", None)
    got = advice.s4(js)
    assert [(f.code, f.severity, f.subject) for f in got] == [("S4", "P1", "company:peers")]


def test_every_fixed_wording_is_free_of_banned_words():
    words = H.templates()
    assert len(words) > 20
    for w in words:
        assert advice.banned_in(w) == [] and advice.banned_in(w, advice.VALUATION_WORDS) == [], w
    for name, fn in MODELS.items():
        assert advice.check(deck.build(fn())) == [], name


# ---------- pure, bounded ----------
def test_the_same_model_gives_the_same_deck_whatever_was_built_between():
    a1 = json.dumps(to_json(deck.build(F.cement())), sort_keys=True, ensure_ascii=False)
    deck.build(F.hospital())
    deck.build(F.bank())
    a2 = json.dumps(to_json(deck.build(F.cement())), sort_keys=True, ensure_ascii=False)
    assert a1 == a2


def test_a_deck_and_its_gates_stay_within_the_memory_budget():
    m = F.cement()
    run.docs(m, deck.build(m))              # warm the imports and fonts
    tracemalloc.start()
    try:
        run.docs(m, deck.build(m))
        _cur, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 120 * 1024 * 1024, peak
