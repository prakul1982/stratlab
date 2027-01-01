"""Release 3 builder B: the lens on the page, in the analysis deck and in the guide (done = every golden theme shows its lens on all three
with three or more populated KPIs or an explicit "not disclosed", every count the same on every surface, every release 2 check and parity
at zero findings).

Also: a family's KPIs are never pooled across families; a reader filling a KPI's key later makes it disclosed with no other change; a
company's reported segments give a reported segment mix and who-sells-what marks; pipeline.run takes the lens asker (a fake: no network)."""
import re
import pytest

from app.theme_engine import pipeline, store
from app.theme_engine.contracts import (Company, CompanyFigures, FigureValue, LayerDef, Membership, MembershipDecision, Ops, Period, Segment,
                                        SourceRef)
from app.theme_engine.docs import refs, spec as S, web
from app.theme_engine.lens import library as L
from app.theme_engine.model.build import build_model
from tests.theme_engine import r2b_fixtures as F

GOLDEN = F.golden_slugs()
LENS_KINDS = {"analysis": "sector_lens", "web": "sector_lens", "guide": "numbers"}


def three(model, about=None, primer=None):
    return web.all_three(model, about, None, primer)


def lens_sections(docs) -> dict:
    return {k: next(s for s in d.sections if s.kind == LENS_KINDS[k]) for k, d in docs.items()}


def kpi_table(sec):
    return next(b for b in sec.blocks if b.kind == "table" and b.id.endswith(("lens_kpis", "numbers_kpis_table")))


def problems(model, docs):
    out = [(sp.kind, f.code, f.subject, f.message) for sp in docs.values() for f in S.check(sp, model) if f.severity in ("P0", "P1")]
    return out + [("parity", f.code, f.subject, f.message) for f in S.parity(list(docs.values()))]


@pytest.mark.parametrize("slug", GOLDEN)
def test_every_golden_theme_shows_its_lens_on_the_page_the_deck_and_the_guide(slug):
    model, about = F.golden(slug)
    fam = model.lens.family
    assert L.get(fam) is not None, slug
    rows = model.lens.kpi_status[fam]
    pop = [r for r in rows if r["status"] == "populated"]
    nd = [r for r in rows if r["status"] == "not_disclosed"]
    assert len(pop) >= 3 or nd, slug
    docs = three(model, about)
    assert problems(model, docs) == []
    secs = lens_sections(docs)
    # (changed on purpose, lens174, the owner, 16 Dec 2026: the lens page shows the family's CORE measures, its tiles, table and line;
    # the extended ones are in the deck's and the page's appendix table, and in the guide's measure cards, every one of them, so nothing
    # of the wider set is dropped)
    core = [r for r in rows if r.get("core", True)]
    ext = [r for r in rows if not r.get("core", True)]
    cpop = [r for r in core if r["status"] == "populated"]
    cnd = [r for r in core if r["status"] == "not_disclosed"]
    for kind, sec in secs.items():
        assert sec.blocks[0].kind == "kpi_tiles" and sec.blocks[0].meta["family"] == fam, (slug, kind)
        tiles = sec.blocks[0].meta["tiles"]
        # (changed on purpose, vet, 13 Dec 2026: the measures disclosed by at least three companies first; a median of one bank was a tile)
        from app.theme_engine.docs.sections.lens import tile_order
        assert [t["key"] for t in tiles] == [r["id"] for r in tile_order(model, cpop)][:len(tiles)] and len(tiles) >= min(3, len(cpop))
        table = kpi_table(sec)
        # (changed on purpose, design, 13 Dec, round 2: a measure no company has stored is one honest line under the table, not a row
        # of "not disclosed": the table's rows are the measures disclosed, the line names every other one)
        # (changed on purpose, polish, 13 Dec 2026: in the guide, a table longer than its tiles lists the measures beyond them, the
        # tiles printing the others; a bank's ten measures and its line ran off the page)
        beyond = [r for r in cpop if r["id"] not in {t["key"] for t in tiles}]
        # (changed on purpose, vet, 13 Dec 2026: the deck and the page too when the table is longer than eight rows: live private banks'
        # whole table, the tiles' four again, went to the appendix and left the tiles alone on a page 49% full)
        from app.theme_engine.docs.sections.lens import LENS_TABLE_MAX
        want = beyond if beyond and len(beyond) < len(cpop) and (kind == "guide" or len(cpop) > LENS_TABLE_MAX) else cpop
        assert [r["key"] for r in table.rows] == [r["id"] for r in want]
        for r, k in zip(table.rows, want):
            text = r["cells"]["value"]["text"]
            assert text, (slug, k["id"])                                               # never a blank
            assert r["cells"]["value"]["ref"] == k["ref"] and text == refs.display(model, k["ref"])
        if cnd:
            assert table.excluded_note.startswith("Not stored for any company counted")
            assert all(k["name"] in table.excluded_note for k in cnd), slug             # never a stand-in figure: named, not shown
        core_names = [k["name"] for k in core]
        for k in ext:                                                                   # the lens page names its core measures only
            assert k["name"] not in table.excluded_note or any(k["name"] in c for c in core_names), (slug, kind, k["id"])
        assert not {r["key"] for r in table.rows} & {k["id"] for k in ext} and not {t["key"] for t in tiles} & {k["id"] for k in ext}
        if ext and kind != "guide":
            # every extended measure in the appendix's table of measures: its definition, then its median where disclosed (the
            # model's cell), "too few" where fewer than three disclose it; one none has is named as not stored (never a blank, never a stand-in)
            notes = next(b for s in docs[kind].sections for b in s.blocks if b.id == "notes")
            got = {r["key"]: r["cells"].get("means") for r in notes.rows}
            for k in ext:
                if k["status"] != "populated":          # ov266: named together as not stored, never explained one by one
                    none = got["kpi:none"]
                    assert f"kpi:{k['id']}" not in got and none["text"].startswith("For any company counted: ") and k["name"] in none["text"] and not none.get("ref")
                    continue
                spans = got[f"kpi:{k['id']}"]
                assert isinstance(spans, list) and spans[0]["text"].startswith(k["definition"].rstrip(".")), (slug, kind, k["id"])
                if k["status"] == "populated" and refs.usable(model, k["ref"]):
                    cell = next(sp for sp in spans if sp.get("ref") == k["ref"])
                    assert cell["text"] == refs.display(model, k["ref"])
                else:
                    assert any(sp.get("ref") == k["ref"] + "#n" for sp in spans) and "too few" in spans[-1]["text"]
        if ext and kind == "guide":
            # every extended measure in the guide's measure cards: a card for each one disclosed (its median), the others named under them
            means = next(s for s in docs["guide"].sections if s.id == "numbers_means").blocks[0]
            cards = {i["key"] for i in means.meta["items"]}
            assert {k["id"] for k in ext if k["status"] == "populated"} <= cards, slug
            assert all(k["id"] in cards or k["name"] in means.excluded_note for k in ext), slug
        # the segment mix and who sells what: a visual, or words that say "not disclosed"
        kinds = {b.id.split("_", 1)[1]: b for b in sec.blocks if b.id.endswith(("segment_mix", "who_sells_what"))}
        assert set(kinds) == {"segment_mix", "who_sells_what"}
        for b in kinds.values():
            assert b.visual or "not found" in b.rows[0]["spans"][0]["text"]
    # one headline, one set of lens counts, one string per KPI on every surface
    assert len({s.headline for s in secs.values()}) == 1
    counts = [d.counts for d in docs.values()]
    assert counts[0] == counts[1] == counts[2]
    assert (counts[0]["lens_disclosed"]["value"], counts[0]["lens_not_disclosed"]["value"], counts[0]["lens_kpis"]["value"]) == \
        (len(pop), len(nd), len(rows))
    # (changed on purpose, design, 13 Dec: the page's title is its finding, the first disclosed measures' medians and how many are not
    # disclosed, not the count of measures read)
    # (changed on purpose, 30 Dec 2026, ov r1: a family that is under two thirds of the companies counted is named first, "Of the 27 automobile
    # companies, median ...", so its median is never read as the theme's)
    assert re.match(r"(?:Median|Of the [\d,]+ [\w -]+, median) ", secs["analysis"].headline) and any(sp.get("ref") for sp in secs["analysis"].headline_spans)


def test_the_golden_lenses_are_the_themes_own_families():
    want = {"private-banks": "banks", "insurance": "insurance", "it-services": "it_services", "indian-pharma": "pharma",
            "hospitals": "hospitals", "fmcg": "fmcg", "automotive": "autos", "chemicals-india": "chemicals", "utilities": "power",
            "telecom": "telecom", "textiles": "textiles", "nbfcs": "nbfc", "air-conditioners": "durables",
            "us-semiconductors": "semiconductors", "us-reits": "reits",
            # (changed on purpose, rel164, 12 Dec: gold6's six themes joined the golden set; defence reads the capital goods lens, whose
            # theme words name defence)
            "cement": "cement", "defence": "capital_goods", "real-estate": "real_estate", "metals-mining": "metals",
            "capital-goods": "capital_goods", "us-software": "software"}
    assert {s: F.golden(s)[0].lens.family for s in GOLDEN} == want


def test_a_family_s_kpis_are_computed_over_its_own_layers_only():
    model, _ = F.golden("automotive")
    fams = {lid: v["family"] for lid, v in model.lens.layer_families.items()}
    assert fams["passenger-and-utility-vehicle-makers"] == "autos" and fams["tyre-manufacturers"] == "auto_components"
    a = model.aggregates[L.kpi_agg_id("autos", "ebitda")]
    autos = {s for x in model.layers if fams[x.def_.id] == "autos" for s in x.members}
    assert set(a.members) <= autos and a.of == len([s for s in autos if model.companies[s].decision.role == "core"])
    b = model.aggregates[L.kpi_agg_id("auto_components", "ebitda")]
    assert not set(a.members) & set(b.members)
    for lid, v in model.lens.layer_families.items():
        assert v["evidence"] or not v["family"], lid


def _rebuild(model, figs=None, comps=None, segment_maps=None):
    mem = Membership(theme_id=model.header.theme_id, region=model.header.region, name=model.header.name,
                     layers=[x.def_ for x in model.layers], decisions=[mc.decision for mc in model.companies.values()])
    comps = comps or {s: mc.company for s, mc in model.companies.items()}
    figs = figs or {s: mc.figures for s, mc in model.companies.items() if mc.figures}
    return build_model(mem, comps, figs, F.WHEN, claims=model.claims, segment_maps=segment_maps)


def _telecom():
    return next(m for name, m in F.synthetic() if m.lens.family == "telecom")


def test_a_reader_that_fills_a_kpi_key_makes_it_disclosed_on_every_surface():
    model = _telecom()
    before = {r["id"]: r["status"] for r in model.lens.kpi_status["telecom"]}
    assert before["arpu"] == "not_disclosed"
    members = sorted(s for s, mc in model.companies.items() if mc.decision.role == "core" and mc.figures)
    figs = {}
    for i, s in enumerate(sorted(s for s, mc in model.companies.items() if mc.figures)):
        cf = model.companies[s].figures
        v = 2.0 if i == 0 else 180.0 + 10 * i             # the first is outside the ARPU range: held under check, not in the median
        figs[s] = cf.model_copy(update={"ops": Ops(profile=None, family="telecom", kpis={"arpu": FigureValue(
            key="arpu", value=v, unit="₹ a month", period=Period(label="Sep 2026"), source=SourceRef(kind="presentation"))})})
    after = _rebuild(model, figs)
    row = next(r for r in after.lens.kpi_status["telecom"] if r["id"] == "arpu")
    a = after.aggregates[row["ref"]]
    assert row["status"] == "populated" and a.n == len([s for s in members if s in a.members]) and members[0] not in a.members
    assert any(e.symbol == sorted(figs)[0] and e.why.startswith("check") for e in a.excluded)
    assert after.aggregates[L.COUNT_POPULATED].value == model.aggregates[L.COUNT_POPULATED].value + 1
    docs = three(after, None, F.primer_for(after))
    assert problems(after, docs) == []
    for sec in lens_sections(docs).values():
        cell = next(r for r in kpi_table(sec).rows if r["key"] == "arpu")["cells"]["value"]
        assert cell["ref"] == row["ref"] and cell["text"] == refs.display(after, row["ref"])


def _with_segments(model):
    """The telecom theme with reported segments for its counted members (names in the companies' own words, shares of revenue)."""
    names = [("Mobile services", 60.0), ("Homes and fibre broadband", 25.0), ("Enterprise", 10.0), ("Others", 5.0)]
    comps = {}
    for s, mc in model.companies.items():
        c = mc.company
        if mc.decision.role == "core":
            c = c.model_copy(update={"segments": [Segment(name=n, share_pct=p) for n, p in names]})
        comps[s] = c
    return comps


def test_reported_segments_give_the_mix_and_who_sells_what():
    model = _telecom()
    after = _rebuild(model, comps=_with_segments(model))
    seg = after.lens.segments
    assert seg["basis"] == "reported" and seg["reported"]["n"] >= 3
    ids = [x["id"] for x in seg["mix"]]
    assert ids[:3] == ["mobile", "home_broadband", "enterprise"] and "unmapped" in ids
    shares = [refs.value(after, x["share_ref"]) for x in seg["mix"]]
    assert abs(sum(shares) - 100) < 0.5
    some = next(iter(seg["companies"]))
    others = next(m for m in seg["companies"][some] if m["name"] == "Others")
    assert others["method"] == "unallocated" and others["segment"] is None
    assert all(r["marks"]["mobile"]["basis"] == "segment" for r in seg["matrix"]["rows"])
    docs = three(after, None, F.primer_for(after))
    assert problems(after, docs) == []
    for sec in lens_sections(docs).values():
        # (changed on purpose, design, 13 Dec, round 2: three segments or more are drawn as a treemap, the same items)
        mix = next(b for b in sec.blocks if b.kind in ("segment_mix", "treemap") and b.id.endswith("segment_mix"))
        assert mix.meta["basis"] == "reported" and [i["key"] for i in mix.meta["items"]] == ids
        mx = next(b for b in sec.blocks if b.kind == "matrix")
        assert {c["id"] for c in mx.meta["cols"]} >= {"mobile", "home_broadband", "enterprise"}


def test_the_ai_mapping_reaches_the_model_through_segment_maps():
    model = _telecom()
    comps = _with_segments(model)
    comps = {s: c.model_copy(update={"segments": [Segment(name="Wireless", share_pct=70.0), Segment(name="Zeta line", share_pct=30.0)]})
             if c.segments else c for s, c in comps.items()}
    plain = _rebuild(model, comps=comps)
    assert {x["id"] for x in plain.lens.segments["mix"]} == {"mobile", "unmapped"}
    maps = {"telecom": {"Zeta line": {"name": "Zeta line", "segment": "towers", "method": "ai", "confidence": "medium",
                                      "evidence": [{"source": "ai:fake", "says": "Zeta"}]},
                        "Wireless": {"name": "Wireless", "segment": "teleporters", "method": "ai", "confidence": "medium", "evidence": []}}}
    got = _rebuild(model, comps=comps, segment_maps=maps)
    assert {x["id"] for x in got.lens.segments["mix"]} == {"mobile", "towers"}             # a segment not in the taxonomy is never taken


def test_pipeline_run_asks_the_lens_asker_only_about_what_the_rules_leave():
    from app.intel import theme_data as D
    from tests.synthetic_themes_r27 import THEMES
    from tests.test_theme1 import TODAY
    name, fn = next((n, f) for n, f in THEMES if n.startswith("telecom (IN)"))
    region, m, f, market = fn()
    src = D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk)
    v1 = D.build(region, m["sector"], m, src)
    asked = []

    def asker(purpose, system, text):
        import json
        q = json.loads(text)
        asked.append(q)
        return {"map": [{"name": n, "segment": "none", "words": n.split()[0]} for n in q["NAMES"]]}
    st = store.Store(store.MemoryBackend())
    b = pipeline.run(region, m["sector"], m, v1, src, f.get, None, st, built_at=F.WHEN, lens_asker=asker)
    assert b.model.lens.family == "telecom" and b.model.lens.kpi_status["telecom"]
    names = {n for q in asked for n in q["NAMES"]}
    rule_mapped = {x.def_.name for x in b.model.layers
                   if (b.model.lens.segments.get("layers") or {}).get(x.def_.id, {}).get("method") in ("exact", "words")}
    assert not names & rule_mapped
    b2 = pipeline.run(region, m["sector"], m, v1, src, f.get, None, st, built_at=F.WHEN, lens_asker=asker)
    assert b2.model.lens == b.model.lens


def test_the_lens_step_is_pure():
    model, _ = F.golden("telecom")
    again = _rebuild(model)
    assert again.lens == model.lens and again.aggregates == model.aggregates


def test_rankings_compare_parts_of_one_lens_family():
    from app.theme_engine.lens.insights import families_of, insights
    model, _ = F.golden("automotive")
    ranks = [i for i in insights(model) if i.kind == "ranking"]
    assert ranks
    for i in ranks:
        fams = families_of(model, i)
        assert len(fams) <= 1 and "power" not in fams and i.family != "power", i.id
