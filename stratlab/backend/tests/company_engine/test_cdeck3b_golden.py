"""cdeck3b (company plan sections 8 and 11, phase 3 "done when"), on the 15 golden companies' frozen inputs through the whole engine:

- every "must fire" check fires, stands out and is sourced (X1) and worded by template (X3); no "must not fire" check stands out; a check
  "not run" never runs (tests/golden_company/flags_expect.json);
- the Gensol recall test: its pledge, rating downgrades, default and management exits fire from its frozen filed history, through builder A's
  readers, each fact with its filing's link and date;
- the deck served and graded for no one in particular is as it was (no flags page, the same grade or better than phase 2 left it); the deck
  drawn for COMPANY_FLAGS_AUDIENCE (admin) has zero P0, grade B or better, every printed check passing X1-X9, every printed number
  reproducing its id (C1), and no advice word (S1);
- builder A's Gensol-like and steady companies: the first's checks fire, the second's do not (beyond what its made-up history files)."""
import json
from pathlib import Path

import pytest

from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as RF
from app.company_engine.flags import rules as R
from app.company_engine.gates import advice
from app.company_engine.gates import flags as GX
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine import cdeck3b_fixtures as F3

BUILT_AT = "2026-12-16T00:00:00+00:00"
EXPECT = json.loads((Path(__file__).resolve().parents[1] / "golden_company" / "flags_expect.json").read_text(encoding="utf-8"))["companies"]
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}
# phase 2's whole grades (cdeck2a report, its follow-ups): every golden company keeps its grade or better
PHASE2 = {"hdfcbank": 97, "bajfinance": 94, "hdfclife": 97, "apollohosp": 91, "ultracemco": 97, "maruti": 94, "tcs": 97, "sunpharma": 100,
          "hindunilvr": 94, "itc": 94, "tatapower": 97, "bhartiartl": 97, "voltas": 97, "gensoleng": 97, "msft": 91}
# cfix191: two floors moved, each by the one finding named in MOVED (asserted below), never by a deck made worse:
# - bajfinance (94 -> 91): the new reader check W6 (gates/reading.py) reads its method page half empty, as it already was (the definitions
#   table, a few hundredths of an inch too tall beside the diagram, is laid out in the appendix); its findings page is fuller than it was;
# - tatapower (97 -> 94): its one-card management page ("1 changes of its officers filed": W5 and W6) leaves the body for the appendix
#   (docs/sections/management.py, base.CARDS_MIN), leaving 15 body pages: D4.
FLOOR = {**PHASE2, "bajfinance": 91, "tatapower": 94}
MOVED = {"bajfinance": ("W6", "company:page 12"), "tatapower": ("D4", "company")}


def _inputs(slug):
    inp = FX.golden(slug)
    return F3.gensol_history_inputs(inp) if EXPECT.get(slug, {}).get("history") else inp


@pytest.fixture(scope="module")
def builds():
    out = {}
    for s in FX.slugs():
        c = FX.companies()[s]
        out[s] = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=_inputs(s), readers=MB.Readers())
    return out


@pytest.fixture(scope="module")
def plain():
    """The golden builds on their frozen inputs alone (GENSOL without its history): the decks phase 2 graded."""
    out = {}
    for s in FX.slugs():
        c = FX.companies()[s]
        out[s] = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(s), readers=MB.Readers())
    return out


def test_the_expectations_name_known_checks_and_golden_companies():
    ids = set(R.by_id())
    for slug, e in EXPECT.items():
        assert slug in FX.slugs(), slug
        for k in ("must_fire", "must_not_fire", "not_run"):
            assert set(e.get(k, [])) <= ids, (slug, k)
        assert not set(e.get("must_fire", [])) & set(e.get("must_not_fire", []))


@pytest.mark.parametrize("slug", sorted(EXPECT))
def test_must_fire_must_not_fire_and_not_run(builds, slug):
    e = EXPECT[slug]
    m = builds[slug].model
    by = {f.id: f for f in m.flags}
    out = {f.id for f in R.standouts(m)}
    for fid in e.get("must_fire", []):
        f = by.get(fid)
        assert f is not None and fid in out, (slug, fid, [x.id for x in m.flags])
        assert GX._x1(f) == [] and GX._x3(f) == [], (slug, fid)
        assert any(str(x.source.ref).startswith("http") and x.source.filed_at for x in f.facts if x.text_template_id and R.W.fired(x.text_template_id))
    for fid in e.get("must_not_fire", []):
        assert fid not in out, (slug, fid)
    for fid in e.get("not_run", []):
        assert fid not in by, (slug, fid)
    assert [h.id for h in builds[slug].flags] == []                     # nothing held on the golden set


def test_the_gensol_recall_fires_every_filed_event_with_its_filing():
    b, spec = F3.gensol_built()
    m = b.model
    head = {f.id for f in R.headlined(m)}
    assert {"pledge", "rating_action", "default", "management_exits"} <= head
    rating = next(f for f in m.flags if f.id == "rating_action")
    assert {x.slots.get("rating") for x in rating.facts} >= {"CARE D", "[ICRA]D"}
    exits = next(f for f in m.flags if f.id == "management_exits")
    assert exits.facts[0].slots["k"] == 2
    pledge = next(f for f in m.flags if f.id == "pledge")
    assert sum(1 for x in pledge.facts if x.text_template_id.startswith("pledge.invoked")) >= 3
    for f in m.flags:
        for x in f.facts:
            assert x.source.title and x.source.filed_at, (f.id, x.text_template_id)
    js = to_json(spec)
    printed = GX.printed_ids(js)
    assert {"pledge", "rating_action", "default", "management_exits"} <= printed
    r = run.whole(b, spec)
    assert r.counts["P0"] == 0 and RANK[r.grade] >= RANK["B"], [(x.code, x.subject, x.message) for x in r.findings if x.severity == "P0"]
    words = " ".join(t for s in js["sections"] if s["kind"] in ("flags", "positives") for _w, t in advice.ours(s)).lower()
    for w in ("fraud", "red flag", "suspicious", "diversion", "avoid", "sell", "score"):
        assert f" {w} " not in f" {words} ", w


@pytest.mark.parametrize("slug", FX.slugs())
def test_the_served_deck_is_unchanged_and_keeps_its_grade(plain, slug):
    b = plain[slug]
    r = run.whole(b, b.spec)
    assert r.counts["P0"] == 0 and r.score >= FLOOR[slug], (slug, r.grade, r.score, [(f.code, f.subject) for f in r.findings])
    if slug in MOVED:
        assert MOVED[slug] in {(f.code, f.subject) for f in r.findings}, (slug, [(f.code, f.subject) for f in r.findings])
    kinds = [s.kind for s in b.spec.sections]
    assert "flags" not in kinds and "positives" not in kinds
    method = next(s for s in b.spec.sections if s.kind == "method")
    assert any(row["key"] == "later:flags" for x in method.blocks if x.id == "gaps" for row in x.rows)


@pytest.mark.parametrize("slug", FX.slugs())
def test_the_admin_deck_carries_the_checks_and_passes(builds, slug):
    b = builds[slug]
    spec = deck.build(b.model, audience="admin")
    kinds = [s.kind for s in spec.sections]
    assert "flags" in kinds
    r = run.whole(b, spec)
    assert r.counts["P0"] == 0, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]
    assert RANK[r.grade] >= RANK["B"], (slug, r.grade, r.score)
    assert S.c1(spec, b.model, RF) == []
    assert [f for f in r.findings if f.code.startswith("X")] == []
    assert advice.s1(spec) == []
    method = next(s for s in spec.sections if s.kind == "method")
    assert not any(row["key"] == "later:flags" for x in method.blocks if x.id == "gaps" for row in x.rows)
    if any(R.stands_out(p) for p in b.model.positives):
        assert "positives" in kinds                                         # X7: balance


def test_builder_as_gensol_like_company_fires_and_the_steady_one_does_not():
    from tests.company_engine import cdeck3a_fixtures as A
    sun = serve.build("IN", "SUNLIT", built_at=BUILT_AT, inputs=A.sunlit(), readers=MB.Readers()).model
    out = {f.id for f in R.standouts(sun)}
    assert {"rating_action", "management_exits", "exceptional_recurring", "pledge"} <= out
    by = {f.id: f for f in sun.flags}
    assert by["pledge"].measure.value == 85.0 and by["pledge"].facts[0].text_template_id == "pledge.extreme"
    assert by["rpt_loans"].facts[0].text_template_id == "rpt_loans.extreme" and "rpt_loans" in out     # the owner's fixed levels
    assert R.fired(by["rpt_growth"])
    assert by["management_exits"].company_said is not None                  # the reason filed is quoted (X6)
    steady = serve.build("IN", "STEADY", built_at=BUILT_AT, inputs=A.steady(), readers=MB.Readers()).model
    sout = {f.id for f in R.standouts(steady)}
    assert not sout & {"rating_action", "management_exits", "exceptional_recurring", "rpt_growth", "rpt_loans", "default"}
    assert "rating_upgrade" in {p.id for p in steady.positives if R.stands_out(p)}


def test_the_checks_leave_no_trace_between_builds():
    a1 = serve.build("IN", "GENSOL", built_at=BUILT_AT, inputs=_inputs("gensoleng"), readers=MB.Readers())
    serve.build("IN", "TCS", built_at=BUILT_AT, inputs=FX.golden("tcs"), readers=MB.Readers())
    a2 = serve.build("IN", "GENSOL", built_at=BUILT_AT, inputs=_inputs("gensoleng"), readers=MB.Readers())
    assert to_json(a1.model) == to_json(a2.model) and a1.model_key == a2.model_key
