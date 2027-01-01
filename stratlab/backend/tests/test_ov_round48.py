"""Release 266: a group counted by one of its businesses is said to be, beside its own whole figures, and every figure set against its part is that business's; who is
outside a theme; which companies are of no part; and what a part is said to hold."""
from __future__ import annotations

import copy

import pytest

from app import adds_up as A
from app.theme_engine import files
from app.theme_engine.docs import refs as R
from app.theme_engine.docs import spec as S
from app.theme_engine.model.build import by_segment
from app.theme_engine.narrative import text as T
from tests.theme_engine.test_wb211_workbook import _small


# ---------- a group counted by one of its businesses ----------
def _spec(model, kind):
    return files.document(model, kind, {}, None)


@pytest.fixture(scope="module")
def grouped():
    """Eight companies in two parts, the largest by its steel alone (a quarter of it)."""
    model, syms = _small(segs={0: 25.0, 5: 40.0})
    return model, syms


@pytest.mark.parametrize("kind", ["analysis", "web", "guide"])
def test_a_group_counted_by_a_business_adds_up_and_is_said_to_be(grouped, kind):
    """Two live themes had no build that passes (31 and 33 P0): the table at the back prints the group whole, its totals hold one business of it, and nothing said so."""
    model, syms = grouped
    spec = _spec(model, kind)
    assert [f"{x.section}/{x.block}: {x.what}" for x in A.faults(kind, spec)] == []
    assert [f for f in S.c5(S.DocSpec.model_validate(spec))] == [] == [f for f in S.c7(S.DocSpec.model_validate(spec))]
    if kind == "guide":
        return
    rows = {r["key"]: r for s in spec["sections"] for b in s["blocks"] if b.get("id") == "notes" for r in b["rows"]}
    assert {f"counted:{syms[0]}", f"counted:{syms[5]}"} <= set(rows)
    said = "".join(c["text"] for c in rows[f"counted:{syms[0]}"]["cells"]["means"])
    assert said.startswith("Counted by its Steel business: ") and "in no median" in said
    # without that line the totals do not come to what is printed, and the check still says so
    bare = copy.deepcopy(spec)
    for s in bare["sections"]:
        for b in s["blocks"]:
            if b.get("id") == "notes":
                b["rows"] = [r for r in b["rows"] if not str(r["key"]).startswith("counted:")]
    assert any("printed added up gives" in x.what for x in A.faults(kind, bare))


def test_what_stands_against_a_part_s_total_is_what_the_part_counts(grouped):
    """A group's whole sales stood beside "73.5%" of a part that sells less than they are."""
    model, syms = grouped
    s, t = syms[0], syms[1]
    assert R.in_part(model, t, "revenue") == f"co:{t}:revenue" and R.own_part(model, t) == ""
    assert R.in_part(model, s, "revenue") == f"co:{s}:counted:revenue" and R.own_part(model, s) == "Steel"
    name, rev, cap = by_segment(model)[s]
    assert name == "Steel" and rev == pytest.approx(R.value(model, f"co:{s}:revenue") / 4) and cap == pytest.approx(R.value(model, f"co:{s}:cap") / 4)
    assert R.value(model, f"co:{s}:share:a") == pytest.approx(rev / R.value(model, "layer:a:revenue:sum") * 100, abs=0.06)
    with pytest.raises(R.UnknownRef):
        R.resolve(model, f"co:{t}:counted:revenue")
    assert S.measure_of(f"co:{s}:counted:revenue") == S.measure_of(f"co:{t}:revenue") == "revenue"


def test_a_row_that_leaves_a_table_takes_its_bar_with_it():
    bar = lambda k: {"key": k}          # noqa: E731
    s = {"blocks": [{"id": "t", "kind": "table", "rows": [{"key": "a"}, {"key": "b"}]},
                    {"id": "v", "kind": "layer_bars", "meta": {"table": "t", "members": ["a", "b", "c"], "layers": [bar("a"), bar("b"), bar("c")], "dropped": []}},
                    {"id": "w", "kind": "layer_bars", "meta": {"table": "elsewhere", "members": ["c"], "layers": [bar("c")]}}]}
    A._with_their_table(s)
    assert s["blocks"][1]["meta"]["members"] == ["a", "b"] and s["blocks"][1]["meta"]["layers"] == [bar("a"), bar("b")]
    assert s["blocks"][2]["meta"]["members"] == ["c"]


# ---------- a sentence in spans is read whole ----------
@pytest.mark.parametrize("spans,whole", [
    ([{"text": "The line on "}, {"text": "A Co", "name": "A", "url": "https://x"}, {"text": " is from Wikipedia, CC BY-SA."}], True),
    ([{"text": "The lines on "}, {"text": "A Co", "name": "A"}, {"text": " and "}, {"text": "B Co", "name": "B"}, {"text": " are from Wikipedia, CC BY-SA."}], True),
    ([{"text": "Its largest business, "}, {"text": "A Co", "name": "A"}, {"text": " said, is sold on to"}], False),
    ([{"text": "The rest of the sales are of"}], False)])
def test_a_sentence_is_judged_whole_and_a_cut_one_still_fails(spans, whole):
    got = [t for _, t in S._span_texts(S.words("w", spans).rows, "w")]
    assert len(got) == 1 and (T.placeholder(got[0]) is None) is whole


# ---------- who is outside the theme, and who is of no part ----------
def _co(sym, name, industry, about, cap=1000, rev=500):
    return {"symbol": sym, "name": name, "sector": "X", "industry": industry, "about": about, "cap_cr": cap, "revenue_cr": [rev]}


def _built(theme, parts, cos, where):
    """(the membership, {symbol: (role, part's name)}) of a theme whose stored map has `parts` [(name, description, [symbols])]."""
    from app.theme_engine import universe as U
    from tests.theme_engine.r1a_fixtures import World, _c
    by = {c["symbol"]: c for c in cos}
    chain = [{"layer": n, "description": d, **({"official": True} if n.startswith("Other ") else {}),
              "companies": [_c(s, by[s]["name"], by[s]["about"], by[s]["industry"], basis="industry" if n.startswith("Other ") else "ai") for s in syms]} for n, d, syms in parts]
    w = World(cos, {"sector": theme, "theme": theme, "region": where, "value_chain": chain})
    mem, _ = U.build_membership(where, theme, w.m, src=w.src(), **w.readers())
    name = {x.id: x.name for x in mem.layers}
    return mem, {d.symbol: (d.role, name.get(d.layer_id)) for d in mem.decisions}


GLASS = "Kiln glass makers"


@pytest.mark.parametrize("where", ["IN", "US"])
def test_a_part_s_own_words_put_its_outsiders_outside_the_theme(where):
    """A theme's first part was "... makers and unrelated product firms", shown shortened to the makers' name with hundreds of other firms' sales in it."""
    mk = [_co(f"KG{i}", f"Kiln {i} Ltd", "Glass", "The company designs and manufactures kiln glass for furnace makers.") for i in range(4)]
    out = [_co(f"UN{i}", f"Padlock {i} Ltd", "Locks", "The company manufactures padlocks and door handles for homes.", 9000, 9000) for i in range(3)]
    tr = [_co(f"GT{i}", f"Pane {i} Ltd", "Glass", "The company distributes kiln glass to furnace builders through its own depots.") for i in range(4)]
    mem, at = _built("Kiln glass", [(f"{GLASS} and unrelated product firms", "These companies make kiln glass; the rest are unrelated firms grouped only by their filing.",
                                     [c["symbol"] for c in mk + out]),
                                    ("Kiln glass distributors", "These companies distribute kiln glass.", [c["symbol"] for c in tr])], mk + out + tr, where)
    assert {at[c["symbol"]] for c in mk} == {("core", GLASS)}
    assert {at[c["symbol"]] for c in out} == {("adjacent", "Outside the theme")}
    x = next(x for x in mem.layers if x.name == "Outside the theme")
    assert x.role == "adjacent" and x.no_business()
    d = next(d for d in mem.decisions if d.symbol == "UN0")
    assert "unrelated" in d.reasons[0] and "nothing it says of itself names" in d.reasons[0]


def test_a_part_s_name_is_never_cut_to_say_fewer_companies_than_it_holds():
    from app.theme_engine.universe.layers import shorter_name
    from app.theme_engine.universe import part_fit as PF
    for n in ("Specialty and regulated gas suppliers and unrelated product firms", "Early stage clinical biotech developers and blank-check shell companies"):
        assert shorter_name(n) == n
        assert PF.outsiders_said(n)
    assert PF.without_outsiders("Kiln glass makers and unrelated product firms") == "Kiln glass makers"
    assert PF.without_outsiders("Holding and shell companies") == "Holding and shell companies"          # nothing is left of it that names a business
    # said of the theme's own companies, or denied, it is no such part
    for n in ("Shell and tube exchanger makers", "Kiln glass makers"):
        assert PF.outsiders_said(n) == ""
    assert PF.outsiders_said("", "Sales are unrelated to housing demand.") == "" == PF.outsiders_said("", "It is not a shell company.")


def test_a_company_of_no_part_is_in_other_and_out_of_the_part_s_median():
    """A power line builder among the gas importers, a boat maker among the drones: neither its official industry nor its own words say the part's work."""
    mk = [_co(f"KG{i}", f"Kiln {i} Ltd", "Glass", "The company builds furnace linings of kiln glass in its own plants.") for i in range(12)]
    tr = [_co(f"GT{i}", f"Pane {i} Ltd", "Glass", "The company distributes kiln glass to furnace builders through its own depots.") for i in range(12)]
    odd = _co("ODD", "Spanwell Ltd", "Bridge building", "The company builds bridges and flyovers, and uses kiln glass in its lamps.")
    _mem, at = _built("Kiln glass", [("Furnace lining plants", "These companies line furnaces in their own plants.", [c["symbol"] for c in mk]),
                                     ("Kiln glass distributors", "These companies distribute kiln glass.", [c["symbol"] for c in tr]),
                                     ("Other kiln glass companies", "", ["ODD"])], mk + tr + [odd], "IN")
    assert at["ODD"][1] == "Other companies"
    assert {at[c["symbol"]][1] for c in mk} == {"Furnace lining plants"} and {at[c["symbol"]][1] for c in tr} == {"Kiln glass distributors"}


def test_a_part_named_by_the_theme_s_acronym_is_named_by_its_words_in_full():
    """"Room AC brands", in a theme of air conditioners: a maker of fans and air conditioners says its work, a maker of fans and heaters does not."""
    from types import SimpleNamespace as NS

    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe import classify as CL
    from app.theme_engine.universe import part_fit as P
    x, y = (LayerDef(id=i, name=n, definition="", order=k) for k, (i, n) in enumerate((("a", "Room AC brands"), ("b", "Compressor plants"))))
    ctx = NS(theme="Air conditioners", layers=[x, y], theme_words=CL.work_stems("Air conditioners"), layer=lambda i: {"a": x, "b": y}.get(i))
    assert P.said_work("It makes fans, Air Conditioners and water heaters.", ctx, x)
    assert not P.said_work("It makes fans and water heaters.", ctx, x) and not P.said_work("It makes Air Conditioners.", ctx, y)


def test_other_never_holds_more_than_a_tenth_of_the_theme():
    """The gate refuses a theme whose "Other" does (M3): the largest of those sent there go back first."""
    from types import SimpleNamespace as NS

    from app.theme_engine.gates import membership as GM
    from app.theme_engine.universe import part_fit as PF
    assert PF.OTHER_MAX == GM.OTHER_MAX
    cands = {f"C{i}": NS(facts={"years": []}, revenue=10.0) for i in range(20)} | {"BIG": NS(facts={"years": []}, revenue=90.0), "SMALL": NS(facts={"years": []}, revenue=1.0)}
    v = {s: NS(role="core", layer="a", reasons=["placed"]) for s in cands}
    for s in ("BIG", "SMALL"):
        v[s].layer, v[s].reasons = PF.OTHER, ["placed", "sent"]
    sent = {"BIG": "a", "SMALL": "a"}
    PF._with_room(v, cands, NS(region="IN"), sent)
    assert v["BIG"].layer == "a" and v["SMALL"].layer == PF.OTHER and sent == {"SMALL": "a"}
    assert v["BIG"].reasons[0] == "placed" and "more than a tenth" in v["BIG"].reasons[1]


def test_a_part_of_several_businesses_has_no_share_rank_or_median():
    from app.theme_engine.contracts import LIST_ONLY
    from app.theme_engine.model.build import build_model
    from app.theme_engine.narrative import headlines as H
    from app.theme_engine.narrative import layer_text as LT
    from tests.theme_engine import r2b_fixtures as F
    model, syms = _small()
    from app.theme_engine.contracts import Membership
    layers = [x.def_.model_copy(update={"name": "Other companies", "min_members": LIST_ONLY}) if x.def_.id == "b" else x.def_ for x in model.layers]
    got = build_model(Membership(theme_id="t", region="IN", name="Steel works and sellers", layers=layers, decisions=[c.decision for c in model.companies.values()]),
                      {s: c.company for s, c in model.companies.items()}, {s: c.figures for s, c in model.companies.items()}, F.WHEN)
    assert "layer:b:ebitda:median" in model.aggregates and "layer:b:ebitda:median" not in got.aggregates and "b" not in got.lens.peer_shares
    assert H.largest_layer(model) == "b" and H.largest_layer(got) is None          # (they have the most sales, and are no part to name)
    assert R.value(got, "theme:revenue:sum") == R.value(model, "theme:revenue:sum")
    assert "several businesses" in LT.role_line(got, "b") and "Fewer than" not in LT.role_line(got, "b") and "1000000" not in LT.no_median(got)
    for kind in ("analysis", "web"):
        spec = _spec(got, kind)
        assert A.faults(kind, spec) == []
        assert "Other companies has the highest" not in str(spec)


# ---------- "checked in its own words" ----------
@pytest.mark.parametrize("where", ["IN", "US"])
def test_checked_in_its_own_words_only_where_they_name_its_part_s_business(where):
    """An electrical engineer under fuel retail was "checked in its own words" for the word fuel."""
    from types import SimpleNamespace as NS

    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe import classify as CL
    from app.theme_engine.universe import part_fit as PF
    from app.theme_engine.universe import roles as RO
    from app.theme_engine.universe.candidates import Cand
    parts = [LayerDef(id="r", name="Lamp oil refining and fuel retail", definition="They refine lamp oil and sell it at their own counters."), LayerDef(id="p", name="Wick makers", definition="They weave wicks.")]
    ctx = CL.Ctx(region=where, theme="Lamp oil", theme_id="t", layers=parts, phrases=[], theme_industries=["Oil refiners"])
    co = lambda s, ind, about: Cand(symbol=s, name=f"{s} Ltd", industry=["X", ind], about=about, sources={"map"})          # noqa: E731
    told = co("TOLD", "Retail", "The company runs fuel retail counters in forty towns.")
    word = co("WORD", "Electrical equipment", "The company makes switchgear for plants that burn fuel.")
    home = co("HOME", "Oil refiners", "The company refines lamp oil at two sites.")
    dumb = co("DUMB", "Oil refiners", "The company was set up in 1985 and is listed.")
    assert [PF.names_part(c, ctx, parts[0], {}) for c in (told, word, home, dumb)] == [True, False, True, False]
    # and what its place rests on is said as it is: the official industry where that is the theme's, else the theme's own list
    for c, kind in ((word, "index_list"), (dumb, "industry_code")):
        v = CL.Verdict(symbol=c.symbol, role="core", layer="r", confidence="medium", quote=c.about, of_part=False)
        assert [e.kind for e in RO.decision_of(v, c, ctx).evidence] == [kind, "description_quote"]
        v.of_part = True
        assert RO.decision_of(v, c, ctx).evidence[0].kind == "description_quote"


# ---------- what a part is said to hold ----------
def test_the_sales_of_a_theme_s_companies_are_said_to_be_theirs_counted_whole():
    """"₹27 lakh cr of the theme's ₹27 lakh cr": a coal miner's or an oil group's whole sales are its own, never "the theme's sales"."""
    import re

    from app.theme_engine.narrative.layer_text import WHOLE, counted_whole
    plain, syms = _small()
    mixed, _ = _small(segs={0: 25.0})
    assert counted_whole(plain) == WHOLE == counted_whole(mixed, "b") and counted_whole(mixed) == WHOLE + " but for {name:" + syms[0] + "}" == counted_whole(mixed, "a")
    said = lambda spec: " ".join(a or b for a, b in re.findall(r"'text': (?:'([^']*)'|\"([^\"]*)\")", str(spec)))          # noqa: E731
    for model in (plain, mixed):
        for kind in ("analysis", "web", "guide"):
            spec = _spec(model, kind)
            words = said(spec) + " " + " ".join(str(b.get("how_to_read") or "") + " " + str(b.get("title") or "") for s in spec["sections"] for b in s["blocks"])
            assert WHOLE in words and not re.search(r"\b(?:theme|part|chain)['’]s (?:own |total |whole |[₹$][\d,. a-z]+ )?(?:sales|revenue)\b|of the theme['’]s [₹$]", words), kind
            assert A.faults(kind, spec) == []


# ---------- the back pages: the marks and measures this document prints ----------
def test_the_back_lists_the_marks_and_measures_printed_and_the_lens_title_counts_its_own_table():
    """"3 of the 15 measures" over a table of two; a page and a half of measures no company has; flags no figure carried."""
    from app.theme_engine.docs import web
    from app.theme_engine.docs.sections import base as B
    from app.theme_engine.figures import marks
    from tests.theme_engine import r2b_fixtures as F
    seen = set()
    for slug in ("utilities", "private-banks", "us-software"):
        model, about = F.golden(slug)
        spec = web.all_three(model, about, None, F.golden_primer(slug))["analysis"]
        notes = next(b for s in spec.sections for b in s.blocks if b.id == "notes")
        got = {r["cells"]["mark"]["text"] for r in notes.rows if str(r["key"]).startswith("mark:")}
        seen |= got
        cells = [x for s in spec.sections for b in s.blocks for x in S._walk([[r for r in b.rows if not str(r["key"]).startswith("mark:")], b.meta], b.id)]
        assert {t for t, _ in marks.STATES} & got == {t for t, _ in marks.STATES if any(c[1].strip() == t for c in cells)}, slug
        flags = {marks.mark_of(R.company_figure(model, s, k)) for sec in spec.sections for s, k in B.marked_cells(model, sec)}
        assert {g for g, _ in marks.MARKS.values()} & got == {marks.name(c) for c in flags}, slug
        lens = next(s for s in spec.sections if s.id == "sector_lens")
        table = next(b for b in lens.blocks if b.id == "lens_kpis")
        main = [k for k in model.lens.kpi_status[model.lens.family] if k.get("core", True)]
        assert R.value(model, "lens:kpis_main:count#of") == len(main) and R.value(model, "lens:kpis_main:count") + R.value(model, "lens:kpis_main_not:count") == len(main)
        assert len(table.rows) <= R.value(model, "lens:kpis_main:count")
        said = [x.get("ref") for x in lens.headline_spans]
        assert not {"lens:kpis_populated:count", "lens:kpis_not_disclosed:count"} & set(said)
        kpis = [r["key"] for r in notes.rows if str(r["key"]).startswith("kpi:")]
        assert set(kpis) - {"kpi:none"} == {f"kpi:{k['id']}" for k in model.lens.kpi_status[model.lens.family] if k["status"] == "populated"}
    assert "Counted" in seen


def test_no_title_leaves_one_word_alone_on_its_last_line():
    from app.theme_engine.layout import measure as ms
    from app.theme_engine.layout import paginate as PG
    w = PG.tk.CONTENT_W - PG.MARK_ROOM
    base = "The companies counted keep a steady share of what they sell and the largest of them grew faster than all the others did in the latest full year of"
    alone = 0
    for n in range(8, len(base.split()) + 1):
        for tail in ("sales", "2025", "revenue growth"):
            title = " ".join(base.split()[:n] + [tail])
            size = PG.title_size(title, w)
            was, got = ms.wrap(title, size, w, head=True), ms.wrap(title, size, ms.no_lone_word(title, size, w, head=True), head=True)
            alone += len(was) > 1 and " " not in was[-1]
            assert len(got) == len(was) and " ".join(got) == title and (len(got) == 1 or " " in got[-1]), title
    assert alone          # (some of them did)
    assert ms.no_lone_word("Revenue", 20, w, head=True) == w


@pytest.mark.parametrize("name,text", [("State Bank of Example", "It is an Indian Multinational, Public Sector banking and financial services statutory body headquartered in Mumbai."),
                                       ("State Bank of Example", "State Bank of Example is an Indian multinational public sector bank and financial services statutory body headquartered in Mumbai."),
                                       ("Example Water Corp", "The company is a water and sewer services body corporate based in Ohio.")])
def test_what_the_law_calls_a_company_is_not_its_line(name, text):
    from app import one_sentence as O
    assert O.why_not(text, name) == "a legal form, not a business" and O.said(text, name) == ""
    assert O.said("It is a public sector bank offering loans and deposits to households and businesses.", name).startswith(name + " is a public sector bank")


def test_a_refiner_held_by_its_parent_is_in_the_themes_sales_once():
    """Oil and gas, asked of the live theme: HPCL and MRPL are in ONGC's consolidated sales, Chennai Petroleum in Indian Oil's. The names as the filings have them."""
    from app.intel import theme_data as D
    from app.theme_engine.figures import consolidation as C
    names = {"ONGC": "Oil & Natural Gas Corporation Limited", "HINDPETRO": "Hindustan Petroleum Corporation Limited", "MRPL": "Mangalore Refinery and Petrochemicals Limited",
             "IOC": "Indian Oil Corporation Limited", "CHENNPETRO": "Chennai Petroleum Corporation Limited"}
    held = {"MRPL": [("Oil and Natural Gas Corporation Ltd", 71.6), ("Hindustan Petroleum Corporation Limited", 17.0)],
            "HINDPETRO": [("Oil and Natural Gas Corporation Limited", 54.9)], "CHENNPETRO": [("INDIAN OIL CORPORATION LIMITED", 51.9), ("NAFTIRAN INTER TRADE COMPANY LTD", 15.4)]}

    class Filed:
        def shareholding(self, s):
            return {"q": {"2026-09-30": {"rows": [[n, "", "promoter", 1, p] for n, p in held[s]]}}} if s in held else None
    got = D.parents_of(list(names), names, Filed())
    assert {s: p["parent"] for s, p in got.items()} == {"MRPL": "ONGC", "HINDPETRO": "ONGC", "CHENNPETRO": "IOC"}
    sales = {"ONGC": 608663.0, "HINDPETRO": 441771.0, "MRPL": 88667.0, "IOC": 784415.0, "CHENNPETRO": 63148.0}
    assert sum(C.netted(sales, "revenue", got)[0].values()) == 608663.0 + 784415.0


def test_a_companys_share_of_a_part_says_it_is_of_its_companies_counted_whole():
    """"Tata Consultancy Services has 34.4% of the sales of Large-scale outsourcing": of the sales of the companies in it, each counted whole."""
    from app.theme_engine.docs import web
    from app.theme_engine.docs.sections import base as B
    from tests.theme_engine import r2b_fixtures as F
    seen = 0
    for slug in ("utilities", "us-software"):
        model, about = F.golden(slug)
        spec = web.all_three(model, about, None, F.golden_primer(slug))["analysis"]
        for sec in spec.sections:
            if sec.id.startswith(("layer:", "profile:")) and "%" in sec.headline and " of the " in sec.headline:
                assert ", counted whole" in sec.headline or " business" in sec.headline, sec.headline
                assert B.title_fits(sec.headline_spans), sec.headline
                seen += 1
    assert seen > 3


def test_a_page_that_leaves_out_a_group_counted_by_a_business_says_so(grouped):
    """"67.5% of the operating profit comes from" two parts, the page silent that the cigarettes of ITC were in none of it: the margins on file are the whole group's."""
    from app.theme_engine.docs.sections import base as B
    from app.theme_engine.viz import bold
    model, syms = grouped
    def said(s):
        return " ".join(z["text"] for z in _spans(s.model_dump()["blocks"]))
    one, none = _small(segs={0: 25.0})[0], _small()[0]
    pages = {k: {s.id: said(s) for s in S.DocSpec.model_validate(_spec(m, "analysis")).sections} for k, m in (("two", model), ("one", one), ("none", none))}
    for k in ("economics", "bridge"):
        assert "are those of the whole groups, not of the businesses counted, so they are left out." in pages["two"][k]
        assert "are the whole group's, not its Steel business's, so they are left out." in pages["one"][k]
        assert "margins on file" not in pages["none"][k]
    assert "Its other figures here are the whole group's." in pages["one"]["layer:a"] and "whole group" not in pages["one"]["layer:b"] + pages["none"]["layer:a"]
    line = lambda m: "".join(x["text"] for x in B.groups_apart(B.Ctx(model=m, kind="analysis"), margins=False))
    assert line(one).startswith(" Only the Steel business of ") and line(one).endswith(" is counted in the theme, so the company is left out.") and line(none) == ""
    # a check of the sentences reads them without their names: none opens in lower case for it
    assert [x for m in (model, one) for x in S.narrative(S.DocSpec.model_validate(_spec(m, "analysis")), m) if "lower case" in x.message] == []
    # the cover draws that business alone under the company's name
    facts = {"name": "Metals", "kicker": "", "foot": "", "tiles": [("Companies counted", "8")]}
    for m, n in ((_small(segs={0: 90.0})[0], 1), (none, 0)):
        assert " ".join(files.page_text(bold.skyline(_spec(m, "analysis"), facts)).split()).count("is drawn as large as its Steel business alone.") == n


def _spans(x):
    """Every piece of text of a page, in its order."""
    if isinstance(x, dict):
        if isinstance(x.get("text"), str):
            yield x
        x = list(x.values())
    for z in x if isinstance(x, list) else []:
        yield from _spans(z)


def test_other_companies_is_no_part_more_for_the_parts_table():
    """A theme of six parts lost the table of their sizes once "Other companies" stood beside them; a theme of seven parts has it on other pages."""
    from app.theme_engine.contracts import LIST_ONLY
    from app.theme_engine.docs.sections import chain as C
    from tests.theme_engine import r2b_fixtures as F
    model, _ = F.golden("automotive")
    ids = [x.def_.id for x in model.layers if x.members]
    def tabled(n, others):
        keep = [x.model_copy(update={"def_": x.def_.model_copy(update={"min_members": LIST_ONLY})}) if others and i == n else x for i, x in enumerate([x for x in model.layers if x.members][:n + others])]
        return any(b.id == "chain_table" for b in C.value_chain(C.Ctx(model=model.model_copy(update={"layers": keep}), kind="analysis")).blocks)
    at = C.TABLE_PARTS
    assert len(ids) > at and tabled(at, 0) and tabled(at, 1) and not tabled(at + 1, 0)
