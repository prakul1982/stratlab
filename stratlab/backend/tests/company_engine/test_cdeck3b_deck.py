"""cdeck3b (company plan section 4 pages 19-20, 6.1 Admin, 9.1 release gating): the flags and positives pages, who gets them
(COMPANY_FLAGS_AUDIENCE, default admin), their ids, the flag_strip visual, the serving and the Admin routes."""
import pytest

from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as RF
from app.company_engine.docs.sections import flags as FLP
from app.company_engine.flags import holds as HO
from app.company_engine.flags import rules as R
from app.company_engine.model import build as MB
from app.theme_engine import bridge
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.layout import blocks as BL
from app.theme_engine.viz import strip
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine import cdeck3b_fixtures as F3

BUILT_AT = "2026-12-16T00:00:00+00:00"


def _low(p):
    F3.set_row(p, "cashflow", "Cash from Operating Activity +", [-5.0, 4.0, -3.0, 6.0, 5.0])
    F3.set_row(p, "ratios_table", "Debtor Days", [40.0, 45.0, 52.0, 60.0])
    F3.set_row(p, "pl", "Sales +", [150.0, 170.0, 180.0, 185.0, 188.0])


@pytest.fixture(scope="module")
def example():
    m = F3.example(_low)
    return R.apply(m, F3.baselines("hospitals")).model


def test_pages_19_and_20_are_drawn_only_for_the_flags_audience(example, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    kinds = lambda a: [s.kind for s in deck.build(example, audience=a).sections]   # noqa: E731
    assert "flags" not in kinds("") and "flags" not in kinds("pro") and "flags" in kinds("admin")
    monkeypatch.setenv("COMPANY_FLAGS_AUDIENCE", "pro")
    assert "flags" in kinds("pro") and "flags" in kinds("owner") and "flags" not in kinds("basic")
    monkeypatch.setenv("COMPANY_FLAGS_AUDIENCE", "nonsense")                   # an unknown audience falls back to admin only
    assert FLP.required() == "admin" and serve.wide("admin")


def test_the_flags_page_leads_with_the_strip_and_headlines_what_stands_out(example):
    spec = deck.build(example, audience="admin")
    sec = next(s for s in spec.sections if s.kind == "flags")
    assert sec.blocks[0].kind == "flag_strip" and sec.blocks[0].visual
    head = S.joined_text(sec.headline_spans)
    assert "checks run" in head and "stand" in head
    out = [r for r in sec.blocks[0].meta["groups"] if r["out"]]
    assert {r["name"]["text"].split(":")[0] for r in out} >= {"Cash from operations against net profit"}
    cards = next(b for b in sec.blocks if b.id == "flags_out")
    assert len(cards.meta["items"]) == len(R.headlined(example)) <= 5
    sub = S.joined_text(cards.meta["items"][0]["sub"])
    assert "This can mean" in sub and "It can also mean" in sub                    # both plain readings, always
    assert S.c1(spec, example, RF) == []


def test_the_flag_ids_reproduce_their_figures(example):
    f = next(x for x in example.flags if x.id == "cfo_to_profit")
    assert RF.display(example, "fl:value@cfo_to_profit").endswith("%") and RF.value(example, "fl:n@cfo_to_profit") == 12
    assert RF.display(example, "fl:median@cfo_to_profit") == "95.0%"
    assert RF.value(example, "flags:run") == len(example.flags) and RF.value(example, "flags:out") == len(R.standouts(example))
    assert RF.usable(example, "flf:conv@cfo_to_profit.0") and RF.value(example, "flf:conv@cfo_to_profit.0") == f.facts[0].slots["conv"]
    with pytest.raises(RF.UnknownRef):
        RF.resolve(example, "fl:value@no_such_check")
    with pytest.raises(RF.UnknownRef):
        RF.resolve(example, "flf:conv@cfo_to_profit.9")


def test_the_method_page_says_how_the_checks_are_made_only_where_they_are_drawn(example):
    def rows(a):
        sp = deck.build(example, audience=a)
        meth = next(s for s in sp.sections if s.kind == "method")
        return {r["key"] for b in meth.blocks if b.kind == "table" for r in b.rows}
    assert "checks" in rows("admin") and "later:flags" not in rows("admin")
    assert "checks" not in rows("") and "later:flags" in rows("")


def test_the_flag_strip_maps_through_the_dots_entry_and_draws_a_row_a_check():
    meta = {"groups": [{"name": {"text": "Cash"}, "value": {"value": 30.0, "text": "30.0%"}, "median": {"value": 95.0, "text": "95.0%"},
                        "p10": {"value": 55.0, "text": "55.0%"}, "p90": {"value": 140.0, "text": "140.0%"}, "out": True},
                       {"name": {"text": "Tax"}, "value": {"value": 25.0, "text": "25.0%"}, "median": {"value": 25.0, "text": "25.0%"},
                        "p10": {"value": 17.0, "text": "17.0%"}, "p90": {"value": 29.0, "text": "29.0%"}, "out": False}]}
    kind, rows, m = bridge.adapt("flag_strip", meta, "Checks")
    assert kind == "valuation_dots" and m["strip"] and len(rows) == 2 and "flag_strip" not in BL.VISUALS
    fn, args, kw = BL._dots(rows, m, None)
    sc = fn(*args, w=8.0, h=3.0, **kw)
    assert sc.meta["rows"] == 2 and sc.meta["out"] == 1 and not sc.overflow
    texts = [" ".join(it.lines) for it, *_ in sc.walk() if isinstance(getattr(it, "lines", None), list)]
    assert "30.0%" in texts and any("55.0% to 140.0%" in t for t in texts)
    empty = strip.flag_strip([{"name": "No family", "value": {"value": 3.0}}], w=6.0, h=2.0)
    assert empty.dropped and empty.meta.get("rows") is None


def test_a_build_holds_what_the_owner_holds_and_keeps_it_off_every_page():
    inp = F3.gensol_history_inputs(FX.golden("gensoleng"))
    b = serve.build("IN", "GENSOL", built_at=BUILT_AT, inputs=inp, readers=MB.Readers(), holds={"pledge": "the owner is checking the filing"})
    assert "pledge" in {h.id for h in b.flags} and "pledge" not in {f.id for f in b.model.flags}
    spec = deck.build(b.model, audience="admin")
    from app.company_engine.gates import flags as GX
    assert "pledge" not in GX.printed_ids(to_json(spec))
    free = serve.build("IN", "GENSOL", built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    assert free.model_key != b.model_key                                       # a hold moves the model's key, so no file is served stale


def test_a_check_that_cannot_be_made_never_fails_the_build(monkeypatch):
    monkeypatch.setattr(R, "apply", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    b = serve.build("IN", "TCS", built_at=BUILT_AT, inputs=FX.golden("tcs"), readers=MB.Readers())
    assert b.model.flags == [] and b.flags == [] and b.spec is not None


def test_the_admin_routes_are_the_plans():
    paths = {(r.path, tuple(sorted(r.methods))) for r in HO.router.routes}
    assert ("/admin/company-engine/flags", ("GET",)) in paths
    assert ("/admin/company-engine/flags/hold", ("POST",)) in paths and ("/admin/company-engine/flags/hold", ("DELETE",)) in paths


def test_the_positives_page_lists_each_positive_with_its_filing():
    c = FX.companies()["sunpharma"]
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden("sunpharma"), readers=MB.Readers())
    spec = deck.build(b.model, audience="admin")
    sec = next(s for s in spec.sections if s.kind == "positives")
    assert sec.blocks[0].kind == "event_line" and S.joined_text(sec.headline_spans).startswith("1 overlooked positive filed")
    assert any(b_.id == "positives_readings" for b_ in sec.blocks)
