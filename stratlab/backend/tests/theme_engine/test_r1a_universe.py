"""Release 1 builder A: stage A, universe and membership (plan rev 2, sections 3, 5 M1-M10 and builder A's items), on the owner's Air
conditioners theme from its companies' stored pages and on synthetic themes of other shapes (r1a_fixtures). No live AI call: the model is
the scripted FakeAI, its answers recorded and replayed."""
import pytest

from app.theme_engine import pipeline, store
from app.theme_engine import universe as U
from app.theme_engine.contracts import Membership
from app.theme_engine.gates import membership as GM
from tests.theme_engine import r1a_fixtures as F

WHEN = "2026-12-12T00:00:00+00:00"
DOD_CORE = {"LGEINDIA", "VOLTAS", "BLUESTARCO", "AMBER", "EPACK", "PGEL"}


def _ac(ai=True, **kw):
    w = F.ac()
    fake = F.ac_ai(bad_first=F.AC_BAD) if ai else None
    b = U.build("IN", F.AC, w.m, w.src(), ask=fake, **{**w.readers(), **kw})
    return w, b, fake


def _by(b):
    return {d.symbol: d for d in b.membership.decisions}


def _gated(w, b):
    """The theme through builder B's pipeline (figures, model, gates) on stage A's membership."""
    return pipeline.run("IN", w.m["sector"], w.m, None, w.src(), w.pages.get, None, store.Store(store.MemoryBackend()), built_at=WHEN,
                        membership=(b.membership, b.companies))


def _descriptions(w):
    return {s: c["about"] for s, c in w.companies.items() if c.get("about")}


# ---------- the Air conditioners case (definition of done) ----------
def test_air_conditioners_core_members_supplier_and_gaps_with_the_model():
    w, b, fake = _ac()
    d = _by(b)
    counted = {s for s, x in d.items() if x.counted()}
    assert counted == DOD_CORE
    assert d["HINDALCO"].role == "supplier" and not d["HINDALCO"].counted()
    # Whirlpool: the AI says core, but its stored words never say AC: listed under review with the reason, a recall gap
    assert d["WHIRLPOOL"].role == "unconfirmed" and d["WHIRLPOOL"].confidence == "low"
    gaps = {(g.symbol, g.gap) for g in b.membership.data_gaps}
    assert ("JCHAC", "page_404") in gaps and ("WHIRLPOOL", "no_segments") in gaps
    rr = {(r.symbol, r.outcome) for r in b.membership.recall_report}
    assert ("JCHAC", "gap") in rr and ("WHIRLPOOL", "gap") in rr and ("LGEINDIA", "in") in rr
    assert d["JCHAC"].role == "unconfirmed" and any("can't be read" in r for r in d["JCHAC"].reasons)
    # the air-compressor maker the AI took for an AC maker is vetoed; the air-cooler maker is out; Havells sells ACs as one line
    assert d["ELGIEQUIP"].role == "excluded" and d["ELGIEQUIP"].vetoes
    assert d["SYMPHONY"].role == "excluded" and d["HAVELLS"].role == "adjacent"
    # every counted member quotes its own stored words verbatim
    for s in counted:
        q = [e for e in d[s].evidence if e.kind == "description_quote"]
        assert q and q[0].text.lower().replace(" ", "") in w.companies[s]["about"].lower().replace(" ", "")
    # the layers keep the theme's acronym; the proposal's grab-bag and two-business name were repaired by the AI's second answer
    assert [x.name for x in b.membership.layers] == ["Room AC brands", "AC contract manufacturers"]
    assert any("grab-bag" in p for p in b.layers_how["problems"]) and fake.calls.count("layers_repair") == 1
    assert b.asker.calls <= 25 and fake.calls == ["terms", "layers", "layers_repair", "classify", "adversarial"]


def test_air_conditioners_on_the_rules_alone_keeps_precision():
    """No AI at all: the five companies whose own words name ACs as their business are core, Hindalco a supplier, JCHAC and Whirlpool gaps;
    LG Electronics India names ACs as one product of many, so the rules list it adjacent (the model's verdict counts it)."""
    w, b, _ = _ac(ai=False)
    d = _by(b)
    assert {s for s, x in d.items() if x.counted()} == DOD_CORE - {"LGEINDIA"}
    assert d["LGEINDIA"].role == "adjacent" and d["HINDALCO"].role == "supplier"
    assert {(g.symbol, g.gap) for g in b.membership.data_gaps} >= {("JCHAC", "page_404"), ("WHIRLPOOL", "no_segments")}
    assert any("never names" in r for r in d["WHIRLPOOL"].reasons)
    assert b.asker.calls == 0 and b.asker.skipped


@pytest.mark.parametrize("ai", [True, False])
def test_air_conditioners_passes_the_membership_gates_through_the_pipeline(ai):
    w, b, _ = _ac(ai=ai)
    assert GM.check(b.membership, None, _descriptions(w)) == []          # M1, M2, M4, M7, M8, M10 on the membership alone
    built = _gated(w, b)
    p0 = [f for f in built.report.findings if f.severity == "P0"]
    assert p0 == [] and built.report.passed
    # M6 (P1): one layer above half the revenue needs the lens's justification (release 3's lens); nothing else is found
    assert {f.code for f in built.report.findings} <= {"M6"}
    rev = built.model.aggregates["theme:revenue:sum"]
    assert "HINDALCO" not in rev.members and set(rev.members) <= DOD_CORE


def test_recorded_answers_replay_with_no_live_call_and_the_same_membership():
    w = F.ac()
    fake = F.ac_ai(bad_first=F.AC_BAD)
    first = U.build("IN", F.AC, w.m, w.src(), ask=fake, record=True, **w.readers())
    rec = first.asker.recorded
    assert rec and first.asker.calls == len(rec)
    again = U.build("IN", F.AC, w.m, w.src(), ask=None, answers=dict(rec), **w.readers())
    assert again.asker.calls == 0 and again.asker.replayed == len(rec)
    assert again.membership.hash == first.membership.hash


def test_the_decision_cache_and_kept_answers_mean_no_second_call():
    w = F.ac()
    st = store.Store(store.MemoryBackend(2000))
    first = U.build("IN", F.AC, w.m, w.src(), ask=F.ac_ai(bad_first=F.AC_BAD), store=st, **w.readers())

    def boom(system, text):
        raise AssertionError("asked again")
    again = U.build("IN", F.AC, w.m, w.src(), ask=boom, store=st, **w.readers())
    assert again.asker.calls == 0 and again.membership.hash == first.membership.hash


def test_classification_runs_in_batches_of_20_within_the_call_budget():
    w = F.ac()
    extra = [F._co(f"XX{i}", f"Cool {i} Ltd", "Household Appliances", f"Cool {i} Ltd makes split air conditioners for homes.", 100 + i, 50 + i)
             for i in range(41)]
    w2 = F.World(list(w.companies.values()) + extra, w.m)
    fake = F.ac_ai()
    b = U.build("IN", F.AC, w2.m, w2.src(), ask=fake, **w2.readers())
    n = len(b.candidates)
    assert fake.calls.count("classify") == -(-n // 20)
    tight = F.ac_ai()
    b2 = U.build("IN", F.AC, w2.m, w2.src(), ask=tight, budget=3, **w2.readers())
    # the budget is spent on the concept terms and layers, and classification leaves the last calls to the second pass
    assert b2.asker.calls == 3 and tight.calls == ["terms", "layers", "adversarial"]
    # what the budget left unasked has the rule's verdict, never no verdict
    assert {d.symbol for d in b2.membership.decisions} == set(b2.candidates)
    assert any(d.decided_by == "rule" for d in b2.membership.decisions)


def test_a_build_is_pure_no_theme_leaks_into_another():
    w = F.ac()
    a1 = U.build("IN", F.AC, w.m, w.src(), **w.readers()).membership.hash
    t = F.two_wheelers()
    U.build("IN", F.TW, t.m, t.src(), **t.readers())
    assert U.build("IN", F.AC, w.m, w.src(), **w.readers()).membership.hash == a1


# ---------- other shapes ----------
@pytest.mark.parametrize("make", [F.banks, F.two_wheelers, F.fmcg])
def test_synthetic_themes_pass_the_membership_gates(make):
    w = make()
    b = U.build("IN", w.m["sector"], w.m, w.src(), **w.readers())
    assert GM.check(b.membership, None, _descriptions(w)) == []
    built = _gated(w, b)
    assert [f for f in built.report.findings if f.severity == "P0"] == [] and {f.code for f in built.report.findings} <= {"M6"}


def test_an_industry_led_theme_counts_its_industry_and_drops_a_delisted_bank():
    w = F.banks()
    b = U.build("IN", F.BANKS, w.m, w.src(), **w.readers(must_lists=[{"symbol": "PBX", "name": "Pvt Bank X Ltd", "source": "Bank index",
                                                                     "why": "in the bank index"}]))
    d = _by(b)
    assert {s for s, x in d.items() if x.counted()} == {"PB0", "PB1", "PB2", "PB3", "PB4", "PBX"}
    assert d["OLDB"].role == "excluded" and "no longer" in d["OLDB"].reasons[0]
    assert [x.name for x in b.membership.layers] == ["Private Sector Bank"]
    assert any(r.symbol == "PBX" and r.source == "index_list" and r.outcome == "in" for r in b.membership.recall_report)


def test_a_steel_maker_with_no_words_in_other_is_listed_never_counted():
    w = F.two_wheelers()
    d = _by(U.build("IN", F.TW, w.m, w.src(), **w.readers()))
    assert d["STEL"].role == "unconfirmed" and not d["STEL"].counted()
    assert any("far from the theme's work" in r for r in d["STEL"].reasons)
    assert d["EVTW"].counted()                 # recalled on its own words, never in the map


def test_a_conglomerate_counts_by_its_theme_segment_and_a_small_segment_does_not():
    w = F.fmcg()
    b = U.build("IN", F.FMCG, w.m, w.src(), **w.readers())
    d = _by(b)
    assert d["CONGL"].role == "conglomerate_segment" and any(e.kind == "segment" for e in d["CONGL"].evidence)
    assert d["CHEMX"].role == "adjacent" and not d["CHEMX"].counted()
    built = _gated(w, b)
    att = built.model.aggregates["theme:revenue:sum"].extra.get("attributed") or {}
    assert att.get("CONGL") == "FMCG - Others"
