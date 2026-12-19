"""cdeck4a (company plan 5.4 and phase 4; research pick 1's theme roll-up): "which companies in this theme carry these" and the theme's
hidden trends, read only from the counted members' stored company flag sets, drawn only for COMPANY_FLAGS_AUDIENCE (admin).

- the documents as served are exactly as before (no roll-up in the context: no section, nothing omitted, the model untouched);
- the roll-up's counts by check, part and positive, worked by hand; each company named links to its company page;
- the trends: capacity coming on stream, margin pressure first in the smaller companies, where working capital is stretching, each firing
  on its case and quiet on its near miss; lenders and too few companies give none; insights without members are as before;
- the admin variant of a golden theme (cement, with ULTRACEMCO's real flag set from its golden build) passes the whole documents' gate
  with no P0 and grade A or B, every printed figure reproducing its id (C1), and no advice or accusing word (company gates S1);
- the flag sets come from the store only: a company with no published model has none; a kept set of an older model is made again."""
import copy

import pytest

from app.company_engine import flagsets
from app.company_engine.gates import advice
from app.theme_engine import hashing, serve_web
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import analysis, web
from app.theme_engine.docs.sections import rollup as RS
from app.theme_engine.docs.sections.base import ctx_for
from app.theme_engine.gates import run
from app.theme_engine.lens import insights as I
from app.theme_engine.model import rollup as R
from app.theme_engine.store import MemoryBackend, Store
from tests.theme_engine import r2b_fixtures as F

P = ("pledge", "Promoter shares pledged")
RA = ("rating_action", "Credit rating actions")
ME = ("management_exits", "Officers and independent directors who left")


def fs(sym, flags=(), pos=(), cw=None, mg=None, wc=None, lender=False, quiet=()):
    """A flag set in flagsets.flag_set's shape: `flags` stand out, `quiet` were run and do not."""
    tr = {}
    if cw is not None:
        tr["cwip_share"] = [["Mar 2025", "2025-03-31", cw * 0.8], ["Mar 2026", "2026-03-31", cw]]
    if mg is not None:
        tr["ebitda_margin"] = [["Mar 2024", "2024-03-31", mg[0]], ["Mar 2025", "2025-03-31", (mg[0] + mg[1]) / 2], ["Mar 2026", "2026-03-31", mg[1]]]
    if wc is not None:
        tr["ccc"] = [["Mar 2023", "2023-03-31", wc[0]], ["Mar 2024", "2024-03-31", wc[0]], ["Mar 2025", "2025-03-31", wc[1]],
                     ["Mar 2026", "2026-03-31", wc[1]]]
    fl = [{"id": i, "name": n, "group": "x", "kind": "event", "stands_out": True, "standing": "no_comparison", "period": "Mar 2026"} for i, n in flags]
    fl += [{"id": i, "name": n, "group": "x", "kind": "measure", "stands_out": False, "standing": "within_range", "period": "Mar 2026"} for i, n in quiet]
    return {"v": flagsets.VERSION, "symbol": sym, "region": "IN", "name": sym, "family": "cement", "lender": lender, "model_key": "k",
            "checks_run": len(fl), "flags": fl, "positives": [{"id": i, "name": n, "period": ""} for i, n in pos], "trends": tr, "changes": None}


@pytest.fixture(scope="module")
def cement():
    return F.golden("cement")


@pytest.fixture(scope="module")
def ultracemco_set():
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    from tests.company_engine import cdeck1a_fixtures as FX
    from tests.company_engine import cdeck3b_fixtures as F3
    c = FX.companies()["ultracemco"]
    b = serve.build(c["region"], c["symbol"], built_at="2026-12-16T00:00:00+00:00", inputs=FX.golden("ultracemco"), readers=MB.Readers(),
                    baselines=F3.baselines_for("ultracemco"))
    return flagsets.flag_set(b.model, b.model_key)


def cement_sets(ultra=None):
    return {"ULTRACEMCO": ultra or fs("ULTRACEMCO", [], [("capacity_commissioned", "Capacity commissioned")], 30, (20, 19.5), (10, 12)),
            "AMBUJACEM": fs("AMBUJACEM", [P], [], 10, (19, 18.8), (5, 8), quiet=[ME]),
            "SHREECEM": fs("SHREECEM", [], [], 35, (24, 23), (20, 22)),
            "JKLAKSHMI": fs("JKLAKSHMI", [RA, ME], [], 8, (14, 10), (30, 45)),
            "INDIACEM": fs("INDIACEM", [RA], [], 5, (10, 6), (40, 60)),
            "KCP": fs("KCP", [P, ME], [], 40, (15, 11), (20, 35)),
            "HEIDELBERG": fs("HEIDELBERG", [], [], 3, (16, 15), (10, 25)),
            "NOTAMEMBER": fs("NOTAMEMBER", [P])}


# ---------- the served documents are as before ----------
def test_served_documents_are_exactly_as_before(cement):
    model, about = cement
    before = hashing.model_hash(model)
    plain = {k: to_json(v) for k, v in web.all_three(model, about, None, F.golden_primer("cement")).items()}
    for kind in ("analysis", "web", "guide"):
        assert not [s for s in plain[kind]["sections"] if s["kind"] in ("carriers", "member_trends")]
        assert not [o for o in plain[kind]["omitted"] if o["kind"] in ("carriers", "member_trends")]
    # a reader outside the audience gets the documents as served, sets or not
    got = R.documents(model, cement_sets(), about, F.golden_primer("cement"), audience="pro")
    assert got["trends"] is None and got["model"] is model
    assert to_json(got["analysis"]) == to_json(analysis.build(model, about)) == plain["analysis"]
    assert hashing.model_hash(model) == before


def test_sections_say_nothing_without_a_rollup(cement):
    model, about = cement
    ctx = ctx_for(model, "analysis", about)
    assert RS.carriers(ctx) is None and RS.member_trends(ctx) is None and ctx.omitted == []


def test_insights_without_members_are_as_before(cement):
    model, _ = cement
    assert I.insights(model) == I.insights(model, None) == I.insights(model, {})


# ---------- the counts ----------
def test_counts_by_check_part_and_positive_worked_by_hand(cement):
    model, _ = cement
    aggs = R.aggregates(model, cement_sets())
    where = R.counted(model)
    assert aggs["rollup:decks"].value == 7 and aggs["rollup:decks"].of == len(where)          # NOTAMEMBER is not counted
    assert aggs["rollup:carry"].value == 4 and aggs["rollup:carry"].of == 7
    assert aggs["rollup:carry"].members == ["AMBUJACEM", "INDIACEM", "JKLAKSHMI", "KCP"]
    assert aggs["rollup:check:pledge:companies:count"].members == ["AMBUJACEM", "KCP"]
    assert aggs["rollup:check:rating_action:companies:count"].value == 2
    assert aggs["rollup:check:management_exits:companies:count"].members == ["JKLAKSHMI", "KCP"]     # AMBUJACEM's ran quiet
    assert aggs["rollup:positive:capacity_commissioned:companies:count"].members == ["ULTRACEMCO"]
    lid = where["KCP"]
    assert aggs[f"rollup:check:pledge:layer:{lid}"].members == ["KCP"]
    assert aggs[f"rollup:layer:{lid}:decks"].members == sorted(s for s in cement_sets() if where.get(s) == lid)
    assert aggs["rollup:co:KCP:checks:count"].value == 2 and aggs["rollup:co:SHREECEM:checks:count"].value == 0
    assert all(k.startswith(R.PREFIX) for k in aggs)


def test_overlay_adds_only_rollup_ids_and_leaves_the_model(cement):
    model, _ = cement
    before = hashing.model_hash(model)
    over, _tr = R.overlay(model, cement_sets())
    added = set(over.aggregates) - set(model.aggregates)
    assert added and all(k.startswith("rollup:") for k in added)
    assert {k: v for k, v in over.aggregates.items() if k in model.aggregates} == model.aggregates
    assert hashing.model_hash(model) == before


# ---------- the trends ----------
def test_trends_fire_on_their_cases(cement):
    model, _ = cement
    tr = I.member_trends(model, cement_sets())
    ids = [i.id for i in tr.insights]
    assert ids[0] == "trend:capacity" and "trend:margin_small" in ids and any(i.startswith("trend:wc:") for i in ids)
    assert tr.named["trend:capacity"] == ["KCP", "SHREECEM", "ULTRACEMCO"]           # 25% or more, largest first
    assert tr.aggregates["rollup:trend:cwip_share:median"].value == 10.0
    assert tr.aggregates["rollup:trend:cwip_high"].value == 3
    from app.theme_engine.narrative import text as T
    for i in tr.insights:                                       # figure-free templates (N1): every number a slot
        assert T.figure_free(T.SLOT.sub("", i.text)), i.text


def test_margin_pressure_needs_the_smaller_half_to_fall_more(cement):
    model, _ = cement
    sets = cement_sets()
    for s in sets:                                             # every company's margin flat: no trend
        sets[s]["trends"]["ebitda_margin"] = [["Mar 2024", None, 15.0], ["Mar 2025", None, 15.0], ["Mar 2026", None, 15.0]]
    assert "trend:margin_small" not in [i.id for i in I.member_trends(model, sets).insights]
    sets2 = cement_sets()
    for s in [s for s in sets2 if "ebitda_margin" in sets2[s]["trends"]]:   # everyone falls alike: not first in the smaller ones
        a = sets2[s]["trends"]["ebitda_margin"][0][2]
        sets2[s]["trends"]["ebitda_margin"][-1][2] = a - 4.0
    assert "trend:margin_small" not in [i.id for i in I.member_trends(model, sets2).insights]


def test_too_few_companies_or_lenders_give_no_trend(cement):
    model, _ = cement
    few = {k: v for k, v in list(cement_sets().items())[:2]}
    assert I.member_trends(model, few).insights == []
    lenders = {k: {**v, "lender": True} for k, v in cement_sets().items()}
    assert I.member_trends(model, lenders).insights == []


def test_working_capital_names_the_part_that_stretches_most(cement):
    model, _ = cement
    tr = I.member_trends(model, cement_sets())
    wc = [i for i in tr.insights if i.id.startswith("trend:wc:")][0]
    lid = wc.id.split(":", 2)[2]
    where = R.counted(model)
    assert lid == where["JKLAKSHMI"]                           # JKLAKSHMI, INDIACEM, KCP, HEIDELBERG: +15, +20, +15, +15 days
    assert tr.aggregates[f"rollup:trend:wc:{lid}:start"].value == 25.0 and tr.aggregates[f"rollup:trend:wc:{lid}:end"].value == 40.0
    assert tr.named[wc.id] == ["INDIACEM", "HEIDELBERG", "JKLAKSHMI", "KCP"]


# ---------- the admin variant through the gates ----------
def _gate(model, docs):
    js = {"analysis": to_json(docs["analysis"]), "web": to_json(docs["web"])}
    return js, run.run_docs(docs["model"], js, scenes=serve_web.scenes_of(js["web"]), paged=("analysis",))


def test_admin_variant_of_cement_passes_the_gate_with_ultracemcos_real_set(cement, ultracemco_set):
    model, about = cement
    assert ultracemco_set["symbol"] == "ULTRACEMCO" and ultracemco_set["checks_run"] >= 5
    docs = R.documents(model, cement_sets(ultracemco_set), about, F.golden_primer("cement"))
    js, rep = _gate(model, docs)
    p0 = [(f.code, f.subject, f.message) for f in rep.findings if f.severity == "P0"]
    assert p0 == [] and rep.grade in ("A", "B"), (rep.grade, [(f.code, f.subject, f.message) for f in rep.findings])
    secs = {s["kind"]: s for s in js["analysis"]["sections"]}
    assert "carriers" in secs and "member_trends" in secs
    # (changed on purpose, gold196: recaptured inputs 19 Dec) ULTRACEMCO's recapture keeps its results filings, and its own exceptional
    # items in 3 of its last 7 quarters stand out, so it carries a check too: 5 of the 7 (4 on the 16 Dec capture)
    ultra_out = any(f["stands_out"] for f in ultracemco_set["flags"])
    assert ultra_out and secs["carriers"]["headline"].startswith(f"{4 + ultra_out} of the 7 companies with a company deck built carry")
    named = [b for b in secs["carriers"]["blocks"] if b["id"] == "carriers_named"][0]
    urls = {r["key"]: r["cells"]["name"]["url"] for r in named["rows"]}
    assert urls["KCP"] == "/research/IN/KCP" and set(urls) == set(cement_sets()) - {"NOTAMEMBER"}
    # the web page carries the same sections (parity P1 is in the gate above)
    assert {s["kind"] for s in js["web"]["sections"]} >= {"carriers", "member_trends"}
    for kind in ("analysis", "web"):
        ours = {**js[kind], "sections": [s for s in js[kind]["sections"] if s["kind"] in ("carriers", "member_trends")]}
        assert advice.s1(ours) == []


@pytest.mark.parametrize("slug", ["it-services", "private-banks", "us-software"])
def test_admin_variant_passes_the_gate_on_other_themes(slug):
    model, about = F.golden(slug)
    where = R.counted(model)
    syms = sorted(where)[:8]
    sets = {s: fs(s, [P] if i % 2 else [], [], 10 + 5 * i, (20 - i, 18 - 2 * i), (10, 12 + 3 * i), lender=slug == "private-banks")
            for i, s in enumerate(syms)}
    docs = R.documents(model, sets, about, F.golden_primer(slug))
    js, rep = _gate(model, docs)
    p0 = [(f.code, f.subject, f.message) for f in rep.findings if f.severity == "P0"]
    assert p0 == [] and rep.grade in ("A", "B"), (rep.grade, [(f.code, f.subject, f.message) for f in rep.findings])
    assert any(s["kind"] == "carriers" for s in js["analysis"]["sections"])
    if slug == "private-banks":
        assert docs["trends"].insights == []


def test_no_deck_built_says_so_in_the_admin_variant_only(cement):
    model, about = cement
    docs = R.documents(model, {}, about)
    js = to_json(docs["analysis"])
    assert not [s for s in js["sections"] if s["kind"] in ("carriers", "member_trends")]
    assert {o["kind"] for o in js["omitted"]} >= {"carriers", "member_trends"}


# ---------- the flag sets come from the store ----------
def test_flag_sets_are_read_from_the_published_model_only(ultracemco_set):
    from app.company_engine.contracts import CompanyModel
    store = Store(MemoryBackend())
    kept: dict = {}
    get = lambda r, s: kept.get((r, s))                     # noqa: E731
    put = lambda r, s, v: kept.__setitem__((r, s), v)       # noqa: E731
    assert flagsets.stored("IN", "ULTRACEMCO", store, get, put) is None          # no published model: no set, nothing read
    from tests.company_engine import cdeck1a_fixtures as FX
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    c = FX.companies()["ultracemco"]
    b = serve.build(c["region"], c["symbol"], built_at="2026-12-16T00:00:00+00:00", inputs=FX.golden("ultracemco"), readers=MB.Readers())
    serve.keep(b, store, "IN", "ULTRACEMCO")
    assert flagsets.published_key("IN", "ULTRACEMCO", store) == b.model_key
    got = flagsets.stored("IN", "ULTRACEMCO", store, get, put)
    assert got["model_key"] == b.model_key and kept[("IN", "ULTRACEMCO")] == got
    assert isinstance(CompanyModel.model_validate(store.get_model(b.model_key)), CompanyModel)
    # a kept set of the same model is used as it is (no model read)
    marked = copy.deepcopy(got)
    marked["name"] = "kept"
    kept[("IN", "ULTRACEMCO")] = marked
    assert flagsets.stored("IN", "ULTRACEMCO", store, get, put)["name"] == "kept"
    # a kept set of another model is made again
    kept[("IN", "ULTRACEMCO")] = {**marked, "model_key": "older"}
    assert flagsets.stored("IN", "ULTRACEMCO", store, get, put)["name"] != "kept"


def test_read_sets_reads_only_the_counted_members(cement):
    model, _ = cement
    asked = []

    def reader(r, s):
        asked.append(s)
        return fs(s) if s == "KCP" else None
    got = R.read_sets(model, reader)
    assert set(got) == {"KCP"} and sorted(asked) == sorted(R.counted(model))


# ---------- the admin route ----------
def test_admin_view_and_deck_from_the_kept_model(cement):
    from app.theme_engine import rollup_view, serve
    model, about = cement
    store = Store(MemoryBackend())
    tid = serve.theme_id("cement", {"_library": "cement"})
    store.put_model("mk", to_json(model), label=tid, region="IN")
    store.publish("IN", tid, "mk", hashing.model_hash(model), "A")
    sets = cement_sets()
    reader = lambda r, s: sets.get(s)                     # noqa: E731
    got = rollup_view.view("IN", "cement", store, reader, about)
    assert got["state"] == "built" and got["kept"] == "published"
    assert (got["decks"], got["carry"], got["counted"]) == (7, 4, len(R.counted(model)))
    assert [c["id"] for c in got["checks"]][:3] == ["rating_action", "management_exits", "pledge"]     # two each, by name
    kcp = [c for c in got["companies"] if c["symbol"] == "KCP"][0]
    assert kcp["url"] == "/research/IN/KCP" and [f["id"] for f in kcp["stand_out"]] == ["pledge", "management_exits"]
    assert [t["id"] for t in got["trends"]][0] == "trend:capacity" and got["trends"][0]["text"].endswith(".")
    assert got["gate"]["counts"]["P0"] == 0 and got["gate"]["grade"] in ("A", "B")
    assert rollup_view.view("IN", "cement", store, reader, about, gate=False, audience="pro")["state"] == "not_allowed"
    assert rollup_view.view("IN", "no such theme", store, reader, about)["state"] == "no_model"
    pdf = rollup_view.deck("IN", "cement", "pdf", store, reader, about)
    assert pdf[:4] == b"%PDF" and len(pdf) > 10_000
