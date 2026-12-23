"""cdeck1a (company plan 3.5, owner decisions 1 and 2, gate K6): the family picker with its evidence, industries.json, the header's
freshness (K9), the industry's own measures (figures/sector.py) and the industry peer set (model/peers.py)."""
from app.company_engine import family as F
from app.company_engine import identity as I
from app.company_engine.figures import quarters as Q
from app.company_engine.figures import sector as S
from app.company_engine.model import build as MB
from app.company_engine.model import peers as P
from app.theme_engine.lens import library as lens
from tests.company_engine import cdeck1a_fixtures as FX

HOSPITAL_LAYER = {"theme": "Hospitals", "layer": "Large multi-specialty hospital networks", "url": "/themes/in/hospitals"}


# ---------- the family ----------
def test_industries_json_names_only_lens_families_written_as_read():
    assert F.problems() == []
    assert set(F.industries().values()) <= set(lens.load())


def test_the_theme_layer_comes_first_then_the_industry_then_the_companys_own_words():
    fp = F.pick(FX.capture(themes=[HOSPITAL_LAYER], industry=("Cement & Cement Products",)))
    assert fp.family == "hospitals" and fp.evidence[0].kind == "theme_layer" and "Large multi-specialty" in fp.evidence[0].text
    fp = F.pick(FX.capture(industry=("Cement & Cement Products",)))
    assert fp.family == "cement" and [e.kind for e in fp.evidence] == ["industry"] and "Cement & Cement Products" in fp.evidence[0].text
    inp = FX.capture(industry=("Miscellaneous",), long_piece={"about": "The company runs hospitals across India.", "tables": {}})
    fp = F.pick(inp)
    assert fp.family == "hospitals" and fp.evidence[0].kind == "words"
    fp = F.pick(FX.capture(industry=("Miscellaneous",)))
    assert fp.family == "" and fp.evidence == []


def test_two_theme_layers_that_disagree_go_to_the_one_most_of_them_name():
    cement = {"theme": "Cement", "layer": "Pan-India integrated producers"}
    fp = F.pick(FX.capture(themes=[HOSPITAL_LAYER, cement, {"theme": "Building materials", "layer": "Cement manufacturing"}]))
    assert fp.family == "cement" and all(e.kind == "theme_layer" for e in fp.evidence) and len(fp.evidence) == 2


def test_a_conglomerate_needs_stated_shares_never_names_alone():
    segs = [{"name": "Hospitals", "share_pct": 40.0, "what": "inpatient hospital care"}, {"name": "Hotels", "share_pct": 35.0, "what": "hotel rooms"},
            {"name": "Cement", "share_pct": 25.0, "what": "grey cement"}]
    inp = FX.capture(industry=("Cement & Cement Products",))
    inp["segments"] = segs
    fp = F.pick(inp)
    assert fp.diversified and fp.family == "hospitals" and "none above 60%" in fp.evidence[0].text
    inp["segments"] = [{**s, "share_pct": None} for s in segs]
    fp = F.pick(inp)
    assert not fp.diversified and fp.family == "cement"
    inp["segments"] = [{**segs[0], "share_pct": 70.0}, {**segs[1], "share_pct": 30.0}]
    assert not F.pick(inp).diversified                          # one family above 60%: not a conglomerate


# ---------- freshness (K9) and the header ----------
def test_figures_older_than_the_latest_results_are_said_so():
    inp = FX.capture()
    qs, _ = Q.quarterly(inp, lender=False)
    assert I.quarter_reported("2026-11-04") == "2026-09-30" and I.quarter_reported("2026-08-12") == "2026-06-30"
    assert I.figures_before(inp, qs, 3) is None                  # results of 4 Nov report Sep 2026, which is stored
    inp["filings"]["results"]["past"].insert(0, "2027-01-20")    # results of Dec 2026 filed, quarters end at Sep 2026
    assert I.figures_before(inp, qs, 3) == "2027-01-20"


def test_the_header_names_its_sources_and_dates():
    m = MB.build(FX.capture(themes=[HOSPITAL_LAYER], long_piece=FX.long_piece()))
    h = m.header
    assert (h.symbol, h.region, h.name, h.family, h.basis, h.fye_month, h.unit) == ("EXAMPLE", "IN", "Example Ltd", "hospitals", "consolidated", 3, "₹ crore")
    # (changed on purpose, live206) "figures to" is the latest filed year's end, never the day the page was read (2026-12-10)
    assert h.prices_as_of == "2026-12-15" and h.figures_as_of == "2026-03-31" and h.latest_filing_at == "2026-11-04"
    assert set(h.input_hashes) >= {"page_facts", "long_piece", "themes"} and "captured_at" not in h.input_hashes
    assert m.themes[0].theme_id == "hospitals" and m.themes[0].layer_name == HOSPITAL_LAYER["layer"] and m.themes[0].counted


# ---------- the industry's own measures ----------
def test_every_kpi_of_the_family_is_carried_with_a_value_or_why_not():
    g = FX.golden("hdfcbank")
    m = MB.build(g)
    spec = lens.get("banks")
    assert [k.id for k in m.lens.kpis] == [k.id for k in spec.kpis] and m.lens.valuation_basis == "pb"
    got = {k.id: k for k in m.lens.kpis}
    assert got["gnpa"].status == "populated" and got["gnpa"].values[0].value == 1.11 and got["casa"].values[0].value == 32.0
    assert got["cet1"].definition and got["cet1"].source_kind and got["cet1"].period


def test_a_hospitals_arpob_occupancy_and_beds_say_why_they_are_missing():
    # (changed on purpose, gold196: recaptured inputs 19 Dec) APOLLOHOSP's recapture holds its document read and the collector's read of its
    # latest presentation, so its ARPOB, occupancy, beds and length of stay are stated, each with its period and source; the measures it
    # still lacks say why, and the collector's held and not-found reads are read on ULTRACEMCO's capture (they were APOLLOHOSP's on 16 Dec)
    m = MB.build(FX.golden("apollohosp"))
    got = {k.id: k for k in m.lens.kpis}
    assert {"arpob", "occupancy", "beds_op", "alos"} <= set(got)
    for k in ("occupancy", "beds_op", "alos"):
        v = got[k].values[0]
        assert got[k].status == "populated" and v.value is not None and v.period.end and v.source.kind == "document_read", k
    # (changed on purpose, depth210: the ARPOB stored is the year to Mar 2025's, over 18 months behind the inputs' date of Dec 2026; the app's
    # own rule for a period that old, sector_metrics.STALE_DAYS, now holds here too, so it is not printed as the latest)
    arpob = got["arpob"].values[0]
    assert got["arpob"].status == "not_disclosed" and got["arpob"].gap == "not_disclosed" and arpob.value is None
    assert "looked for in its latest presentation" in arpob.flags[0]
    assert got["payor_insurance"].gap == "not_disclosed" and got["payor_insurance"].values[0].flags[0].startswith("not disclosed: looked for in")
    assert all(k.values and (k.status == "populated") == (k.gap is None) for k in m.lens.kpis)
    assert any(g.section == "lens" and "payor_insurance" in g.what for g in m.data_gaps)
    u = {k.id: k for k in MB.build(FX.golden("ultracemco")).lens.kpis}
    # (changed on purpose, depth210: its latest presentation states no realisation; it is now worked out from the filed segment revenue and tonnes)
    assert u["cem_realisation"].status == "populated" and u["cem_realisation"].values[0].source.kind == "results_xbrl" and u["cem_realisation"].worked
    assert u["cem_util"].gap == "not_read_yet" and u["cem_util"].values[0].flags[0].startswith(S.NOT_STORED)
    assert "held by the collector's check" in u["cem_util"].values[0].flags[0]


def test_a_kpi_no_source_is_stored_for_is_not_stored_yet():
    # (changed on purpose, depth210: Maruti's document read states its quarter's total sales, which was not matched to units sold; its electric
    # share is the measure no stored source holds)
    m = MB.build(FX.golden("maruti"))
    got = {k.id: k for k in m.lens.kpis}
    ev = got["ev_share"]
    assert ev.status == "not_disclosed" and ev.gap == "not_read_yet" and ev.values[0].flags[0].startswith(S.NOT_STORED)
    assert ev.values[0].value is None
    units = got["unit_sales"]
    assert units.status == "populated" and units.values[0].value == 696654 and units.values[0].period.end == "2026-09-30"


def test_a_diversified_companys_one_business_measures_are_off():
    inp = FX.golden("apollohosp")
    fig = S.company_figures(inp, "hospitals")
    lz, _ = S.company_lens(fig, "hospitals", True, False, "IN", "APOLLOHOSP")
    by = {k.id: k for k in lz.kpis}
    # (changed on purpose, depth210: the owner's RELIANCE) a diversified company's one business's measures are asked, and printed as it states them;
    # only a measure of the group's own accounts is off
    assert by["arpob"].gap == by["occupancy"].gap == "not_read_yet"          # (these figures are the page's alone: no document read is merged here)
    assert by["ebitda"].status == "populated"                    # the filed accounts' measures stay


def test_no_family_no_lens_and_it_says_so():
    lz, gaps = S.company_lens(S.company_figures(FX.capture(), ""), "", False, False, "IN", "EXAMPLE")
    assert lz.kpis == [] and gaps[0].section == "lens" and gaps[0].why == "not_disclosed"


# ---------- the peer set ----------
def peer_facts(families):
    """A peer's stored page: hospitals unless named otherwise, ROCE 10, 12, 14, ..."""
    def read(sym):
        i = int(sym[1:])
        ind = families.get(sym, ("Healthcare Services", "Hospital"))
        return {"symbol": sym, "region": "IN", "name": f"Peer {i}", "industry": list(ind), "roce": 10.0 + 2 * i, "roe": 12.0, "opm": 20.0,
                "years": [{"year": "Mar 2026", "sales": 100.0 * (i + 1), "profit": 10.0 * (i + 1), "opm": 20.0}], "market_cap": 1000.0 * (i + 1),
                "pe": 20.0 + i, "price": 100.0, "price_at": "2026-12-15", "unit": "₹ crore", "basis": "consolidated", "v": 11}
    return read


def peers_input(n=6):
    return {"basis": "industry", "members": [{"symbol": "EXAMPLE", "name": "Itself"}] + [{"symbol": f"P{i}", "name": f"Peer {i}"} for i in range(n)]}


def test_a_peer_median_counts_every_listed_peer_of_the_same_kind_of_accounts_and_never_the_company():
    inp = FX.capture(peers=peers_input(6))
    p, gaps = P.peer_set(inp, "hospitals", False, peer_facts({"P5": ("Cement & Cement Products",)}))
    assert p.basis == "industry:Hospital" and p.enough and p.self_excluded and "EXAMPLE" not in [m.symbol for m in p.members]
    assert [m.family for m in p.members] == ["hospitals"] * 5 + ["cement"]
    roce = p.aggregates["roce"]
    # changed on purpose, R211: a peer listed on the page is counted in the page's median, whatever its family (it was listed and left out,
    # so one page said "4 peers" and another gave no median): 10, 12, 14, 16, 18, 20
    assert roce.n == 6 and roce.value == 15.0 and "P5" in roce.members
    lender = lambda s: {**peer_facts({})(s), "bank": s == "P5"}          # one that files another kind of accounts is no peer on any page  # noqa: E731
    p, gaps = P.peer_set(inp, "hospitals", False, lender)
    assert [m.symbol for m in p.members] == ["P0", "P1", "P2", "P3", "P4"] and p.aggregates["roce"].n == 5
    assert any("P5" in g.what for g in gaps)
    p, gaps = P.peer_set(inp, "hospitals", False, peer_facts({}))
    assert not [g for g in gaps if g.why == "too_few_peers"]


def test_too_few_peers_means_no_median():
    inp = FX.capture(peers=peers_input(2))                       # changed on purpose, R211: three peers make a median on every page (it was four)
    p, gaps = P.peer_set(inp, "hospitals", False, peer_facts({}))
    assert not p.enough and p.aggregates == {} and [g.why for g in gaps] == ["too_few_peers"]
    p, gaps = P.peer_set(inp, "hospitals", False, None)          # no peer figures in the inputs: listed, never counted
    assert len(p.members) == 2 and not p.enough and all(m.figures == {} for m in p.members)
    assert {g.why for g in gaps} == {"not_read_yet", "too_few_peers"}


def test_a_lenders_peers_have_no_ebitda_median():
    inp = FX.capture(peers=peers_input(5))
    p, _ = P.peer_set(inp, "banks", True, peer_facts({f"P{i}": ("Banks", "Private Sector Bank") for i in range(5)}))
    # cfix191: the peers' medians are kept under the company's own ids (model/peers.OWN_KEY): the EBITDA margin's is "ebitda_margin"
    assert p.enough and not set(p.aggregates) & {"ebitda_margin", "ebitda", "roce", "ev_ebitda", "debt_equity"}
