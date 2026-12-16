"""cdeck4b (company plan section 4 row 21, phase 4; research-picks pick 2): what changed since the last deck.

- the card is a diff of two published versions, pure (no AI): new results against the quarter before and a year before, promises
  settled, holding and pledge changes, rating actions, the industry's own measures with a later period, the results filing, and the checks
  of the filings new or cleared (for COMPANY_FLAGS_AUDIENCE only);
- every figure the page prints is a "chg:*" id of the model (C1), the page is drawn after the findings only when an earlier version exists,
  and says nothing when none does;
- the last two published versions are kept per company (bounded), a rebuild of the same inputs gives the same card and key, and a new card
  is a new model key;
- on the 15 golden companies, a deck with the page has no P0 and grade B or better; with no earlier version the deck is unchanged."""
import pytest

from app.company_engine import changes as CH
from app.company_engine import contracts as K
from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as R
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.docs import spec as S
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine import fake_company as F

BUILT_AT = "2026-12-16T00:00:00+00:00"
RANK = {"A": 5, "B": 4, "C": 3, "F": 1}


def older_and_newer():
    """A hospital chain's two versions: the older one stops at Jun 2026 with the promoter at 61%, a promise pending and ARPOB to its
    fifth quarter; the newer one has Sep 2026's results, the promoter at 60%, the promise met, a rating action and the sixth quarter."""
    new = F.hospital()
    promise = K.Promise(what="Add 500 beds by March 2026", period="FY26", target="500 beds", actual="520 beds", result="met",
                        said_on="2025-05-20")
    rating = K.Rating(date="2026-11-20", agency="CRISIL", instrument="Long-term bank facilities", rating="CRISIL AA+", outlook="Stable",
                      action="upgrade", previous="CRISIL AA", source_ref=K.SourceRef(kind="filing", ref="https://nsearchives.nseindia.com/r1.pdf"))
    new = new.model_copy(update={"management": K.Management(promises=[promise]), "ratings": [rating]})
    own = new.ownership
    qs = [q.model_copy(update={"promoter": 61.0}) for q in own.quarters[:-1]]
    old_lens = new.lens.model_copy(update={"kpis": [k.model_copy(update={"values": k.values[:-1] if len(k.values) > 1 else k.values})
                                                    for k in new.lens.kpis]})
    old = new.model_copy(update={"quarterly": new.quarterly.model_copy(update={"quarters": new.quarterly.quarters[:-1]}),
                                 "ownership": own.model_copy(update={"quarters": qs}), "lens": old_lens,
                                 "management": K.Management(promises=[promise.model_copy(update={"result": "pending", "actual": ""})]),
                                 "ratings": [], "header": new.header.model_copy(update={"built_at": "2026-11-02T00:00:00+00:00"})})
    return old, new


@pytest.fixture(scope="module")
def card():
    old, new = older_and_newer()
    return CH.card(new, CH.snapshot(old), "k-old", to_key="k-new")


def test_the_card_sets_the_new_quarter_against_the_one_before_and_a_year_before(card):
    res = card["results"]
    assert (res["quarter"], res["prev_quarter"], res["year_ago_quarter"]) == ("Sep 2026", "Jun 2026", "Sep 2025")
    sales = next(r for r in res["rows"] if r["line"] == "sales")
    # fake_company.quarters: sales 6000 + 100 i over 13 quarters (Sep 2026 is i = 12, Jun 2026 11, Sep 2025 8)
    assert (sales["now"], sales["prev"], sales["year_ago"]) == (7200.0, 7100.0, 6800.0)
    assert sales["qoq"] == pytest.approx(100 / 7100 * 100) and sales["yoy"] == pytest.approx(400 / 6800 * 100)
    opm = next(r for r in res["rows"] if r["line"] == "opm")
    assert opm["change_kind"] == "pts" and opm["qoq"] == pytest.approx(opm["now"] - opm["prev"])
    assert res["source"] == "page" and card["since"] == "2026-11-02" and card["date"] >= card["since"]


def test_the_card_names_settled_promises_holdings_ratings_measures_and_the_filing(card):
    assert [(p["result"], p["was"]) for p in card["promises"]] == [("met", "pending")]
    promoter = next(r for r in card["holding"]["rows"] if r["category"] == "promoter")
    assert (promoter["from"], promoter["to"], promoter["pts"]) == (61.0, 60.0, -1.0)
    assert card["holding"]["quarter"] == "Sep 2026" and card["holding"]["since_quarter"] == "Jun 2026"
    assert [r["action"] for r in card["ratings"]] == ["upgrade"] and card["ratings"][0]["url"].startswith("https://")
    assert {b["id"] for b in card["business"]} == {"arpob", "occupancy"}           # beds have one period: nothing later
    arpob = next(b for b in card["business"] if b["id"] == "arpob")
    assert (arpob["value"], arpob["since_value"], arpob["change_kind"]) == (59000, 57800, "pct")
    assert card["filing"] == {"date": "2026-11-05", "title": "Results", "url": "https://nsearchives.nseindia.com/corporate/ACME_1.pdf"}
    assert [r["category"] for r in card["holding"]["rows"]] == ["promoter", "fii", "public"]    # each moved a tenth of a point or more
    k = card["counts"]
    assert (k["results"], k["promises_met"], k["holding"], k["ratings"], k["business"]) == (1, 1, 3, 1, 2)
    assert k["total"] == sum(v for n, v in k.items() if n != "total")


def test_nothing_new_gives_an_empty_card_and_the_same_version_is_never_its_own_change():
    m = F.hospital()
    c = CH.card(m, CH.snapshot(m))
    assert c["results"] is None and c["holding"] is None and c["business"] == [] and CH.empty(c)
    assert CH.previous([{"key": "k1", "base": "b1", "snapshot": {}}], "b1") is None
    kept = [{"key": "k2", "base": "b2", "snapshot": {"v": 1}}, {"key": "k1", "base": "b1", "snapshot": {"v": 1}}]
    assert CH.previous(kept, "b2")["key"] == "k1" and CH.previous(kept, "b3")["key"] == "k2"


def test_a_results_filing_with_a_later_quarter_gives_the_new_quarter_from_the_filing():
    old, new = older_and_newer()
    src = K.SourceRef(kind="results_xbrl", ref="https://nsearchives.nseindia.com/x.xml")

    def filed(end, label, revenue, profit):
        return K.FiledPeriod(period_end=end, label=label, months=3, basis="consolidated", source_ref=src,
                             lines={"revenue": K.FigureValue(key="revenue", value=revenue, unit="₹ crore", source=src),
                                    "profit": K.FigureValue(key="profit", value=profit, unit="₹ crore", source=src)})
    rf = K.ResultsFiled(quarters=[filed("2025-12-31", "Dec 2025", 6900.0, 790.0), filed("2026-09-30", "Sep 2026", 7200.0, 820.0),
                                  filed("2026-12-31", "Dec 2026", 7500.0, 860.0)])
    c = CH.card(new.model_copy(update={"results_filed": rf}), CH.snapshot(new))
    res = c["results"]
    assert res["source"] == "results_filing" and (res["quarter"], res["prev_quarter"], res["year_ago_quarter"]) == ("Dec 2026", "Sep 2026", "Dec 2025")
    sales = next(r for r in res["rows"] if r["line"] == "sales")
    assert (sales["now"], sales["prev"], sales["year_ago"]) == (7500.0, 7200.0, 6900.0)


def test_the_flags_part_is_for_the_flags_audience_only(monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    c = {"schema": CH.SCHEMA, "flags": {"new": [{"id": "pledge", "name": "Pledge"}], "cleared": []},
         "counts": {"flags_new": 1, "flags_cleared": 0, "results": 0, "total": 1}}
    assert CH.empty(c, "pro") and not CH.empty(c, "admin")
    seen = CH.for_audience(c, "pro")
    assert seen["flags"] == {"new": [], "cleared": []} and seen["counts"]["total"] == 0 and CH.for_audience(c, "admin") is c


# ---------- the ids and the page ----------
@pytest.fixture(scope="module")
def changed():
    old, new = older_and_newer()
    return CH.attach(new, {"key": "k-old", "base": "b-old", "snapshot": CH.snapshot(old)}, "b-new")


def test_the_chg_ids_print_the_cards_figures(changed):
    assert R.display(changed, "chg:now@sales") == "₹7,200 cr" and R.display(changed, "chg:since") == "2 Nov 2026"
    assert R.display(changed, "chg:yoy@sales") == "+5.9%" and R.display(changed, "chg:hold_pts@promoter") == "−1.0 pts"
    assert R.display(changed, "chg:rating_date@0") == "20 Nov 2026" and R.value(changed, "chgn:ratings") == 1
    assert R.display(changed, "chg:biz_now@occupancy") == "69.0%" and R.display(changed, "chg:biz_change@occupancy") == "+2.0 pts"
    for bad in ("chg:now@nope", "chg:hold_pts@nope", "chg:rating_date@5", "chgn:nope", "chg:pledge_from"):
        with pytest.raises(R.UnknownRef):
            R.resolve(changed, bad)
    with pytest.raises(R.UnknownRef):
        R.resolve(F.hospital(), "chg:since")                     # no card: no id


def test_the_model_names_the_version_it_is_set_against(changed):
    old, new = older_and_newer()
    assert "changes" in changed.header.input_hashes and CH.base_key(changed) == CH.base_key(new)
    other = CH.attach(new, {"key": "k-other", "base": "b-other", "snapshot": CH.snapshot(old)}, "b-new")
    assert other.changes == {**changed.changes, "from_key": "k-other"}
    assert other.header.input_hashes["changes"] != changed.header.input_hashes["changes"]
    assert len({serve.model_key(other), serve.model_key(changed), serve.model_key(new)}) == 3


def test_the_page_follows_the_findings_and_prints_every_figure_by_its_id(changed, monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    spec = deck.build(changed)
    kinds = [s.kind for s in spec.sections]
    assert kinds.index("changes") == kinds.index("findings") + 1 == 2
    sec = spec.sections[2]
    assert sec.blocks[0].kind == "kpi_tiles" and sec.blocks[0].visual
    head = S.joined_text(sec.headline_spans)
    assert head.startswith("Since the deck of 2 Nov 2026, the results for Sep 2026 were filed: sales of ₹7,200 cr, +5.9% on Sep 2025")
    keys = {r["key"] for b in sec.blocks if b.kind == "table" for r in b.rows}
    assert {"res:sales", "hold:promoter", "promise:0", "rating:0", "biz:arpob", "filing"} <= keys
    assert S.c1(spec, changed, R) == []
    r = run.docs(changed, spec, laid=False)
    assert r.counts["P0"] == 0, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"]


def test_no_earlier_version_no_page_and_nothing_changed_is_named_on_the_method_page():
    m = F.hospital()
    assert "changes" not in [s.kind for s in deck.build(m).sections]
    same = CH.attach(m, {"key": "k0", "base": "b0", "snapshot": CH.snapshot(m)}, "b1")
    spec = deck.build(same)
    assert "changes" not in [s.kind for s in spec.sections]
    assert any(o["id"] == "changes" and "nothing new" in o["why"] for o in spec.omitted)


def test_checks_new_or_cleared_print_for_the_flags_audience_only(monkeypatch):
    monkeypatch.delenv("COMPANY_FLAGS_AUDIENCE", raising=False)
    old, new = older_and_newer()
    m = CH.attach(new, {"key": "k", "base": "b", "snapshot": CH.snapshot(old)}, "b2")
    c = dict(m.changes)
    c["flags"] = {"new": [{"id": "pledge", "name": "Promoter pledge", "group": "pledge", "period": "Sep 2026"}], "cleared": []}
    c["counts"] = {**c["counts"], "flags_new": 1}
    m = m.model_copy(update={"changes": c})
    rows = lambda a: {r["key"] for s in deck.build(m, audience=a).sections if s.kind == "changes"     # noqa: E731
                      for b in s.blocks if b.kind == "table" for r in b.rows}
    assert "flag:pledge:new" in rows("admin") and "flag:pledge:new" not in rows("pro")


# ---------- kept versions ----------
def test_published_versions_are_kept_two_a_company_and_a_rebuild_gives_the_same_card(monkeypatch):
    store = Store(MemoryBackend())
    old, new = older_and_newer()

    def b(model, key):
        from app.theme_engine.contracts import GateReport
        return serve.Built(model=model, report=GateReport(stage="whole", grade="A", score=97, passed=True), model_key=key)
    CH.note_published("IN", "HOSPX", b(old, "k1"), store, now=1.0)
    first = CH.versions("IN", "HOSPX", store)
    assert [v["key"] for v in first] == ["k1"] and first[0]["snapshot"]["quarter_end"] == "2026-06-30"
    m2 = CH.attach(new, CH.previous(first, CH.base_key(new)), CH.base_key(new))
    assert m2.changes["results"]["quarter"] == "Sep 2026"
    CH.note_published("IN", "HOSPX", b(m2, "k2"), store, now=2.0)
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)] == ["k2", "k1"]
    assert CH.latest_card("IN", "HOSPX", store=store, served_only=False)["results"]["quarter"] == "Sep 2026"
    # a rebuild of the newer inputs is set against the older version again: the same card and the same key
    again = CH.attach(new, CH.previous(CH.versions("IN", "HOSPX", store), CH.base_key(new)), CH.base_key(new))
    assert again.changes == m2.changes and serve.model_key(again) == serve.model_key(m2)
    third = new.model_copy(update={"header": new.header.model_copy(update={"input_hashes": {"page": "sha256:other"}})})
    CH.note_published("IN", "HOSPX", b(third, "k3"), store, now=3.0)
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)] == ["k3", "k2"]          # bounded: two a company


def test_serve_build_sets_the_card_from_the_kept_versions_and_keep_records_the_publish():
    inp = FX.golden("ultracemco")
    c = FX.companies()["ultracemco"]
    b1 = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    assert b1.model.changes is None and "changes" not in b1.model.header.input_hashes
    snap = CH.snapshot(b1.model)
    snap["quarters"], snap["quarter_end"] = snap["quarters"][:-1], snap["quarters"][-2]["end"]
    snap["date"] = "2026-11-02"
    kept = [{"key": "k-prev", "base": "b-prev", "snapshot": snap}]
    b2 = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers(), kept_versions=kept)
    assert b2.model.changes["results"] and b2.model_key != b1.model_key
    assert "changes" in [s.kind for s in b2.spec.sections]
    store = Store(MemoryBackend())
    serve.keep(b2, store, "IN", c["symbol"])
    got = CH.versions("IN", c["symbol"], store)
    assert (len(got) == 1) == bool(getattr(b2.report, "passed", False))


# ---------- the golden set ----------
def _older(snap: dict) -> dict:
    import copy
    s = copy.deepcopy(snap)
    if len(s["quarters"]) >= 2:
        s["quarters"], s["quarter_end"] = s["quarters"][:-1], s["quarters"][-2]["end"]
    if s.get("holding"):
        s["holding"].update(end="2026-03-31", label="Mar 2026")
        if s["holding"].get("promoter") is not None:
            s["holding"]["promoter"] -= 1.2
    for p in s["promises"]:
        if p["result"] in ("met", "missed"):
            p["result"] = "pending"
    for k in s["lens"]:
        k.update(end="2025-01-31", label="Jan 2025")
    s["ratings"], s["date"] = [], "2026-11-02"
    return s


@pytest.fixture(scope="module")
def golden_changed():
    out = {}
    for slug in FX.slugs():
        c = FX.companies()[slug]
        b1 = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())
        kept = [{"key": "k-prev", "base": "b-prev", "snapshot": _older(CH.snapshot(b1.model))}]
        out[slug] = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers(), kept_versions=kept)
    return out


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_deck_with_the_page_passes_for_every_reader(golden_changed, slug):
    b = golden_changed[slug]
    assert "changes" in [s.kind for s in b.spec.sections]
    for spec in (b.spec, deck.build(b.model, audience="admin")):
        r = run.whole(b, spec)
        assert r.counts["P0"] == 0, (slug, [(f.code, f.subject, f.message) for f in r.findings if f.severity == "P0"])
        assert RANK[r.grade] >= RANK["B"], (slug, r.grade, r.score)
        assert S.c1(spec, b.model, R) == []
    # the page holds its picture, the new quarter and the other changes (the rest in the appendix), never a page of its own for them
    from app.theme_engine.bridge import a_spec
    from app.theme_engine.contracts import to_json
    from app.theme_engine.layout import blocks
    from app.theme_engine.layout.paginate import paginate
    pg = paginate(blocks.to_sections(a_spec(to_json(b.spec))))
    on = [pl.block for p in pg.pages if p.kind == "section" and "changes" in (p.sections or [p.section]) for pl in p.placements]
    other = any(x.id == "changes_other" for sec in b.spec.sections for x in sec.blocks)
    assert on[:2] == ["changes_tiles", "changes_results"] and ("changes_other" in on) == other, (slug, on)
