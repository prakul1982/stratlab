"""cdeck1b (company plan phase 1, "done when"): the company deck of each of the 15 golden companies, built from its frozen inputs through
the engine (inputs -> model/build -> gates/company -> docs/deck -> gates/run), with no AI and no read beyond them:

- zero P0 and grade B or better on the whole gate (the model's K checks with the deck's C, L, D, N and S checks);
- every printed number names its id and reproduces it (C1);
- the industry's own measures page is on every deck whose family has measures, and each measure of the family is on it, with its value or
  with why it has none;
- a shadow build of a golden company runs end to end, graded and recorded."""
import contextlib

import pytest

from app import db
from app.company_engine import serve, switch
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections import lens as L
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.docs import spec as S
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-16T00:00:00+00:00"
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}


@pytest.fixture(scope="module")
def builds():
    return {s: serve.build(FX.companies()[s]["region"], FX.companies()[s]["symbol"], built_at=BUILT_AT, inputs=FX.golden(s),
                           readers=MB.Readers()) for s in FX.slugs()}


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_deck_has_no_p0_and_grades_b_or_better(builds, slug):
    b = builds[slug]
    r = run.whole(b, b.spec)
    assert r.counts["P0"] == 0, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]
    assert RANK.get(r.grade, 0) >= RANK["B"], (r.grade, r.score, r.incomplete, [(f.code, f.subject) for f in r.findings])


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_decks_numbers_reproduce(builds, slug):
    b = builds[slug]
    assert S.c1(b.spec, b.model, R) == []


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_deck_carries_its_industrys_measures_with_a_value_or_why(builds, slug):
    b = builds[slug]
    fam = L.family_measures(b.model.header.family, "US" if b.model.header.region == "US" else None)
    sec = next((s for s in b.spec.sections if s.kind == "lens"), None)
    if not fam:
        assert sec is None
        return
    if sec is None:             # (changed on purpose, R211: with none of the measures read the page is left out, and the method page names them)
        why = next(o["why"] for o in b.spec.omitted if o["id"] == "lens")
        assert why.startswith("none of the measures its industry reports (") and not any(k.status == "populated" and k.source_kind != "page" for k in b.model.lens.kpis)
        return
    table = next(x for x in sec.blocks if x.id == "lens_table")
    rows = {r["key"]: r["cells"] for r in table.rows}
    assert {m["id"] for m in fam} <= set(rows)
    for kid, cells in rows.items():
        if cells["latest"].get("ref"):
            assert cells["why"]["text"] == "–"
        else:
            assert cells["latest"]["text"] in L.STATUS.values() and cells["why"]["text"] not in ("", "–"), (kid, cells)
            assert not any(ch.isdigit() for ch in cells["why"]["text"]), cells["why"]


def test_the_banks_deck_shows_its_filed_measures(builds):
    sec = next(s for s in builds["hdfcbank"].spec.sections if s.kind == "lens")
    shown = {r["key"] for r in next(x for x in sec.blocks if x.id == "lens_table").rows if r["cells"]["latest"].get("ref")}
    assert {"casa", "nim", "gnpa", "nnpa", "cet1"} <= shown


def test_a_golden_click_build_runs_end_to_end(monkeypatch):
    # (changed on purpose, rm199: was "a golden shadow build", graded beside today's deck; the shadow builds are gone with it, and a click's
    # build is graded and recorded the same way)
    kv = {}

    def update(key, fn, tries=10):
        new = fn(kv.get(key))
        if new is not None:
            kv[key] = new
        return kv.get(key)
    monkeypatch.setattr(db, "get_setting", lambda k: kv.get(k))
    monkeypatch.setattr(db, "update_setting", update)
    switch.forget()
    serve._clicks.clear()
    serve._files.clear()
    try:
        store = Store(MemoryBackend())
        body = serve.v2_file("IN", "ULTRACEMCO", "pdf", "UltraTech Cement Ltd", store=store, wait=120,
                             builder=lambda r, s, st: serve.build(r, s, st, BUILT_AT, FX.golden("ultracemco"), MB.Readers()))
        assert isinstance(body, bytes) and body[:4] == b"%PDF"
        switch.forget()
        rec = switch.states()["IN:ULTRACEMCO"]
        assert rec["last_ok"] is True and rec["v2"]["counts"]["P0"] == 0 and rec["serve"]["served"] == "new"
        assert store.published("IN", "company:ULTRACEMCO") is not None
    finally:
        switch.forget()
        serve._clicks.clear()
        serve._files.clear()
