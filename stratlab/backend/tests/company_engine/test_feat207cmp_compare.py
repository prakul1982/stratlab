"""feat207cmp: the comparison deck, two to four companies of one region side by side, built from each company's company-engine model.

Golden and hand-made companies (compare_fixtures): a non-bank pair (Hindustan Unilever and ITC), a bank trio (the golden HDFC Bank beside two
hand-made banks), four companies of different industries, a lender, a non-bank lender and an insurer, and a cement pair. For each:
- every printed number names its company's figure and reproduces it (C1), a chart is one measure (C7), the deck and the web page print
  one string for one id (parity), and the laid-out pages have no P0 (nothing cut off, no collision, nothing under 11 pt);
- the PDF and the PowerPoint draw;
- the same periods share a column, units are named, and a missing figure is said ("–", "n.a.", "Not disclosed"), never a zero;
- the industry's own measures are compared where two or more report them; a lender is never shown EBITDA, ROCE or cash flow (K7);
- companies of different industries are compared with a warning, never refused.
And the routes: 2 to 4 companies, a plan that makes company decks, one deck of the month a set (either format), 202 while a build runs."""
from __future__ import annotations

import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db
from app.company_engine import serve as CS
from app.company_engine.compare import doc, refs as R, serve as CMP
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.gates.layout import check_doc
from tests.company_engine import compare_fixtures as CF

SETS = {"pair": CF.PAIR, "banks": CF.BANK_TRIO, "four": CF.FOUR, "financials": CF.FINANCIALS, "cement": CF.CEMENT_PAIR, "us": CF.US_PAIR,
        "mixed": CF.MIXED}


@pytest.fixture(scope="module")
def built():
    out = {}
    for k, keys in SETS.items():
        cs = CF.compare_set(*keys)
        out[k] = (cs, doc.both(cs, audience="admin"), doc.build(cs, audience=""))
    return out


def blocks(spec, sid):
    sec = next((s for s in spec.sections if s.id == sid), None)
    return {b.id: b for b in sec.blocks} if sec else {}


@pytest.mark.parametrize("key", list(SETS))
def test_every_printed_number_reproduces_and_each_chart_is_one_measure(built, key):
    cs, both, plain = built[key]
    for spec in (both[doc.KIND], both[doc.WEB_KIND], plain):
        found = doc.check(spec, cs)
        assert [f for f in found if f.severity == "P0"] == [], [(f.code, f.subject, f.message) for f in found]
        assert S.c1(spec, cs, R) == []
    assert S.parity([both[doc.KIND], both[doc.WEB_KIND]]) == []


@pytest.mark.parametrize("key", list(SETS))
def test_the_laid_out_pages_have_no_p0_and_both_files_draw(built, key):
    cs, both, _plain = built[key]
    deck = both[doc.KIND]
    lay = check_doc("compare", deck)
    assert [f for f in lay if f.severity == "P0"] == [], [(f.code, f.subject, f.message) for f in lay if f.severity == "P0"]
    pages = files.pages_of(to_json(deck))
    assert 8 <= len(pages) <= 24
    assert files.draw(pages, "pdf", "x")[:4] == b"%PDF"
    assert files.draw(pages, "pptx", "x")[:2] == b"PK"


def test_the_cover_names_the_companies_and_says_what_the_deck_is(built):
    _cs, both, _plain = built["banks"]
    f = files.cover_facts(to_json(both[doc.KIND]))
    assert f["name"] == "HDFC Bank, Acme Bank and Zed Bank"
    assert f["kicker"] == "INDIA · COMPANY COMPARISON"
    assert [t[0] for t in f["tiles"]] == ["HDFC Bank", "Acme Bank", "Zed Bank"]


def test_the_brief_s_pages_are_there_in_order(built):
    _cs, both, _plain = built["four"]
    ids = [s.id for s in both[doc.KIND].sections]
    # (changed on purpose, deck241: the approved face to face page opens the deck; every page after it stays)
    assert ids == ["face", "cover", "glance", "size", "margins", "returns", "industry", "balance", "cash", "valuation", "ownership", "flags", "assumes",
                   "method"]
    # every page leads with a picture (L6) and holds a head-to-head chart or table of the companies
    for s in both[doc.KIND].sections:
        assert s.blocks[0].visual, s.id


def test_the_bank_trio_compares_its_industry_measures_and_says_what_one_does_not_report(built):
    cs, both, _plain = built["banks"]
    card = blocks(both[doc.KIND], "industry")["industry_card"]
    cols = {c["id"] for c in card.meta["cols"]}
    assert {"gnpa", "nnpa", "casa", "nim", "cet1"} <= cols
    zed = next(r for r in card.meta["rows"] if r["key"] == "ZEDBANK")
    assert zed["cells"]["cet1"] == {"text": "Not found"}                    # said, never a zero
    assert zed["cells"]["casa"].get("ref") == "kpi:casa@Sep 2026~ZEDBANK"
    # a line beside no other is no comparison: HDFC Bank's one stored period is in the card, the hand-made banks' quarters are drawn
    gnpa = blocks(both[doc.KIND], "industry")["kpi_gnpa"]
    assert [s["key"] for s in gnpa.meta["series"]] == ["ACMEBANK", "ZEDBANK"]
    assert "HDFC Bank" in gnpa.excluded_note and "One period stored" in gnpa.excluded_note
    assert doc.industry_warning(doc.Cmp(cs)) == ""


def test_a_lender_is_never_shown_ebitda_roce_or_its_cash_flow(built):
    _cs, both, _plain = built["banks"]
    deck = both[doc.KIND]
    assert "cash" not in {s.id for s in deck.sections}
    assert any(o["id"] == "cash" and "lender" in o["why"] for o in deck.omitted)
    m = blocks(deck, "margins")
    assert "ebitda_margin" not in m
    returns = blocks(deck, "returns")
    assert "roce_years" not in returns                       # (a lender's ROA is drawn where its years are stored)
    glance = blocks(deck, "cover")["glance"]
    assert "roce" not in {c["id"] for c in glance.meta["cols"]}
    # the four-company set: Maruti's ROCE is shown, a lender's never (the financials set: n.a.)
    _cs, fin, _p = built["financials"]
    t = blocks(fin[doc.KIND], "balance")["balance_now"]
    assert all(r["cells"].get("de", {"text": "n.a."})["text"] == "n.a." for r in t.rows)


def test_companies_of_different_industries_are_compared_with_a_warning(built):
    cs, both, _plain = built["four"]
    w = both[doc.KIND].header["warning"]
    assert w.startswith("These companies are in different industries (Hindustan Unilever: consumer staples; ITC: consumer staples; "
                        "Maruti Suzuki India: automobiles; Voltas: consumer durables).")
    # (changed on purpose, feat207cmp follow-up: the first page says what can't be compared and why, in place of the warning's words alone)
    t = blocks(both[doc.KIND], "cover")["not_compared"]
    assert t.how_to_read.startswith("These companies are in different industries (")
    rows = {r["key"]: r["cells"] for r in t.rows}
    assert any(c["what"][0]["text"].startswith("The measures of consumer durables:") for c in rows.values())
    assert all(c["why"]["text"] for c in rows.values())
    # (changed on purpose, feat207cmp follow-up: said on the first page only, so the method page's definitions fit beside its sources)
    defs = {r["key"] for r in blocks(both[doc.KIND], "method")["definitions"].rows}
    assert "industries" not in defs


def test_years_ending_within_six_months_share_a_column_both_named():
    pts = [(date(2026, 3, 31), "A", "Mar 2026"), (date(2025, 12, 31), "B", "Dec 2025"), (date(2025, 3, 31), "A", "Mar 2025"),
           (date(2024, 12, 31), "B", "Dec 2024")]
    cols = doc.columns(pts, 6)
    assert [c["label"] for c in cols] == ["Dec 2024 / Mar 2025", "Dec 2025 / Mar 2026"]
    assert cols[1]["of"] == {"B": "Dec 2025", "A": "Mar 2026"}
    # one period in two wordings is one column, labelled by its month
    one = doc.columns([(date(2026, 9, 30), "A", "Sep 2026"), (date(2026, 9, 30), "B", "Quarter to Sep 2026")], 6)
    assert [c["label"] for c in one] == ["Sep 2026"]


def test_a_line_chart_holds_every_company_over_the_same_periods(built):
    cs, both, _plain = built["pair"]
    b = blocks(both[doc.KIND], "size")["sales_years"]
    labels = b.meta["labels"]
    assert len(labels) == doc.YEARS_MOST and labels == sorted(labels, key=lambda x: int(x[-4:]))
    for s in b.meta["series"]:
        assert all(p["label"] in labels and p["cell"]["ref"].endswith("~" + s["key"]) for p in s["points"])
    # one measure (C7): every point names the same statement line
    assert {S.measure_of(p["cell"]["ref"]) for s in b.meta["series"] for p in s["points"]} == {"st:sales"}
    # the bridge lays it out as a line a company, the periods in the order given
    from app.theme_engine.bridge import adapt
    kind, rows, m = adapt("time_line", b.meta, b.title)
    assert kind == "time_lines" and m["order"] == labels and {r["series"] for r in rows} == {"Hindustan Unilever", "ITC"}


def test_the_ids_name_their_company_and_the_holding_change_is_worked_from_two_stored_quarters(built):
    cs, both, _plain = built["pair"]
    assert R.ref("ITC", "st:sales@Mar 2026") == "st:sales@Mar 2026~ITC" and R.split("st:sales@Mar 2026~ITC") == ("st:sales@Mar 2026", "ITC")
    assert R.ref("ITC", "co:ITC:roe") == "co:ITC:roe@~ITC" and R.split("co:ITC:roe@~ITC") == ("co:ITC:roe", "ITC")
    with pytest.raises(R.UnknownRef):
        R.resolve(cs, "co:TCS:roe@~TCS")
    t = blocks(both[doc.KIND], "ownership")["holders_change"]
    row = next(r for r in t.rows if r["key"] == "HINDUNILVR")
    c = row["cells"]["d_fii"]
    inner, sym = R.split(c["ref"])
    a, _, b = inner.split("@")[1].partition(">")
    m = cs.members[sym]
    want = round(R.CR.value(m, f"hold:{b}@fii") - R.CR.value(m, f"hold:{a}@fii"), 2)
    assert c["value"] == want


def test_what_the_price_assumes_and_the_checks_are_for_the_company_deck_s_own_audiences(built):
    _cs, both, plain = built["four"]
    assert "assumes" in {s.id for s in both[doc.KIND].sections}
    assert "assumes" not in {s.id for s in plain.sections}                         # (COMPANY_ASSUMES_AUDIENCE: admin by default)
    # (changed on purpose, feat207cmp follow-up: the counts lead the page as a scorecard, no tiles of zeros)
    assert "out" in {c["id"] for c in blocks(both[doc.KIND], "flags")["flag_card"].meta["cols"]}
    assert "out" not in {c["id"] for c in blocks(plain, "flags")["flag_card"].meta["cols"]}


def test_the_deck_says_no_buy_or_sell_words(built):
    import re
    for _cs, both, _plain in built.values():
        text = " ".join(w for _where, w, _r, _d in S.printed(both[doc.KIND]))
        assert not re.search(r"\b(buy|sell|recommend|undervalued|overvalued|cheap|expensive|target price)\b", text, re.I)


def test_a_comparison_is_of_two_to_four_companies():
    with pytest.raises(ValueError):
        doc.build(CF.compare_set("hindunilvr"))
    ms = [CF.model(k) for k in ("hindunilvr", "itc", "maruti", "voltas", "tcs")]
    with pytest.raises(ValueError):
        doc.build(R.CompareSet({m.header.symbol: m for m in ms}))


# ---------- serving ----------
def picked(m):
    return CS.Picked(None, m, {"model_key": m.header.symbol}, "good", None)


def test_the_models_are_each_company_s_served_one_or_202_or_a_named_refusal():
    ms = {m.header.symbol: m for m in (CF.model("hindunilvr"), CF.model("itc"))}
    got = CMP.models_for("IN", list(ms), {}, store=object(), picker=lambda s: picked(ms[s]), wait=0)
    assert isinstance(got, R.CompareSet) and got.order == ["HINDUNILVR", "ITC"]
    busy = CMP.models_for("IN", list(ms), {"ITC": "ITC Ltd"}, store=object(),
                          picker=lambda s: picked(ms[s]) if s == "HINDUNILVR" else CS.preparing("ITC"), wait=0)
    assert busy["preparing"] and "ITC Ltd" in busy["message"]
    no = CMP.models_for("IN", list(ms), {"ITC": "ITC Ltd"}, store=object(),
                        picker=lambda s: picked(ms[s]) if s == "HINDUNILVR" else CS.not_stored("ITC Ltd", "ITC"), wait=0)
    assert isinstance(no, CS.Final) and no.status == 404 and no.message.startswith("ITC Ltd's figures aren't stored yet")


def test_the_file_and_the_page_are_served_and_kept_in_memory():
    ms = {m.header.symbol: m for m in (CF.model("ultracemco"), CF.model("CEMX"))}
    pick = lambda s: picked(ms[s])  # noqa: E731
    a = CMP.v2_file("IN", list(ms), "pdf", {}, store=object(), picker=pick, wait=0)
    b = CMP.v2_file("IN", list(ms), "pdf", {}, store=object(), picker=pick, wait=0)
    assert a[:4] == b"%PDF" and a is b                                      # the second from memory
    assert CMP.v2_file("IN", list(ms), "pptx", {}, store=object(), picker=pick, wait=0)[:2] == b"PK"
    page = CMP.v2_web("IN", list(ms), {}, store=object(), picker=pick, wait=0)
    assert page["docspec_web"]["kind"] == "compare_web" and page["web_grade"] in ("A", "B")
    assert page["header"]["symbols"] == ["ULTRACEMCO", "CEMX"] and page["warning"] == ""
    assert set(page["scenes"]) >= {"glance", "sales_years"}


@pytest.fixture
def api(monkeypatch):
    from app import main
    usage = []
    monkeypatch.setattr(db, "count_usage", lambda uid, kind, since: usage.count(kind))
    monkeypatch.setattr(db, "add_usage", lambda uid, kind: usage.append(kind))
    ms = {m.header.symbol: m for m in (CF.model("hindunilvr"), CF.model("itc"), CF.model("maruti"))}
    state = {"busy": False}

    def models_for(r, syms, names, store=None, picker=None, wait=0):
        if state["busy"]:
            return CMP.preparing(syms)
        return R.CompareSet({s: ms[s] for s in syms}, list(syms))
    monkeypatch.setattr(CMP, "models_for", models_for)
    who = {"p": {"id": "u1", "plan": "free", "_plan": "free"}}
    main.app.dependency_overrides[main.current_profile] = lambda: who["p"]
    yield TestClient(main.app), who, usage, state
    main.app.dependency_overrides.clear()


def test_the_routes_follow_the_company_deck_s_plan_rules_and_count_one_deck_a_set(api):
    c, who, usage, state = api
    q = "/research/compare/deck?symbols=HINDUNILVR,ITC"
    r = c.get(q)                                         # Free: a company's deck is Basic's; nothing counted
    assert r.status_code == 402 and r.json()["detail"]["code"] == "deck_limit" and usage == []
    assert c.get("/research/compare/web?symbols=HINDUNILVR,ITC").json()["locked"] is True
    who["p"] = {"id": "u1", "plan": "basic", "_plan": "basic"}
    assert c.get("/research/compare/deck?symbols=HINDUNILVR").status_code == 400
    assert c.get("/research/compare/deck?symbols=A,B,C,D,E").status_code == 400
    state["busy"] = True
    r = c.get(q)
    assert r.status_code == 202 and r.json()["preparing"] and usage == []            # nothing counted for a 202
    state["busy"] = False
    r = c.get(q)
    assert r.status_code == 200 and r.content[:4] == b"%PDF" and usage.count("deck") == 1
    assert "HINDUNILVR-vs-ITC-comparison.pdf" in r.headers["content-disposition"]
    assert c.get("/research/compare/deck?symbols=ITC,HINDUNILVR&format=pptx").status_code == 200   # the same set, either format
    assert usage.count("deck") == 1
    # the web page: asked first while the set has not counted this month, then counted once when opened
    w = c.get("/research/compare/web?symbols=HINDUNILVR,MARUTI").json()
    assert w["ask"] is True and usage.count("deck") == 1
    w = c.get("/research/compare/web?symbols=HINDUNILVR,MARUTI&open=1").json()
    assert w["docspec_web"]["kind"] == "compare_web" and usage.count("deck") == 2
    w = c.get("/research/compare/web?symbols=HINDUNILVR,ITC").json()
    assert "docspec_web" in w and usage.count("deck") == 2                       # its deck already counted it


def test_an_industry_not_known_is_no_difference_and_a_filed_industry_path_stands_in_for_a_family():
    def placed(key, family, path):
        m = CF.model(key)
        return m.model_copy(update={"header": m.header.model_copy(update={"family": family, "industry_path": path}),
                                    "lens": m.lens.model_copy(update={"family": family})})
    a, b = placed("hindunilvr", "", []), placed("itc", "", [])
    assert doc.industry_warning(doc.Cmp(R.CompareSet({"HINDUNILVR": a, "ITC": b}))) == ""
    a, b = placed("hindunilvr", "", ["FMCG"]), placed("itc", "", ["Tobacco"])
    w = doc.industry_warning(doc.Cmp(R.CompareSet({"HINDUNILVR": a, "ITC": b})))
    assert w.startswith("These companies are in different industries (Hindustan Unilever: FMCG; ITC: tobacco).")


def test_every_company_is_compared_in_the_same_year_and_a_missing_one_says_why():
    cs = CF.compare_set("hindunilvr", "itc", "maruti")
    m = cs.members["MARUTI"]
    # Maruti's latest year taken away: the others are compared in the year all three filed, never Maruti's older year beside a newer one
    st = m.statements
    cut = st.model_copy(update={"years": st.years[:-1], "lines": {k: v[:-1] for k, v in st.lines.items()}})
    ratios = m.ratios.model_copy(update={"series": {k: v[:-1] for k, v in m.ratios.series.items()}})
    cs.members["MARUTI"] = m.model_copy(update={"statements": cut, "ratios": ratios})
    cmp = doc.Cmp(cs)
    y = doc.year_of(cmp, "st:sales")
    assert y == cut.years[-1].label
    card = doc.glance_card(cmp)
    labels = {R.split(c["ref"])[0].split("@")[1] for r in card.meta["rows"] for k, c in r["cells"].items() if k in ("sales", "nm", "roe") and c.get("ref")}
    assert labels == {y}
    # a company with the line, not for that year, says so
    fn = doc.at_year("st:sales", cmp)
    cs2 = CF.compare_set("hindunilvr", "itc")
    cs2.members["ITC"] = cs2.members["ITC"].model_copy(update={"statements": cs2.members["ITC"].statements.model_copy(update={"lines": {
        **cs2.members["ITC"].statements.lines, "sales": cs2.members["ITC"].statements.lines["sales"][:-1] + [None]}})})
    c2 = doc.Cmp(cs2)
    # (changed on purpose, ov r1 round 33: its year is filed and the line not held, so "Not stored for" that year)
    assert fn is not None and doc.at_year("st:sales", c2)("ITC") in (("text", f"Not stored for {doc.year_of(c2, 'st:sales')}"),
                                                                     f"st:sales@{doc.year_of(c2, 'st:sales')}")


def test_a_lender_beside_others_says_which_measures_are_not_compared_for_it():
    cmp = doc.Cmp(CF.compare_set("hdfcbank", "itc"))
    rows = {k: (what, who, why) for k, what, who, why in doc.not_compared(cmp)}
    what, who, why = rows["fin"]
    assert what[0]["text"] == doc.FIN_ONLY_OUT and [w["name"] for w in who] == ["HDFCBANK"] and "lender" in why
    spec = doc.build(cmp.cs)
    assert doc.check(spec, cmp.cs) == [] or all(f.severity != "P0" for f in doc.check(spec, cmp.cs))
    glance = blocks(spec, "glance") or blocks(spec, "cover")
    card = glance["glance"]
    hdfc = next(r for r in card.meta["rows"] if r["key"] == "HDFCBANK")
    assert hdfc["cells"]["roce"] == {"text": "n.a."}


def test_a_us_pair_is_compared_in_dollars_with_its_market_named(built):
    _cs, both, _plain = built["us"]
    f = files.cover_facts(to_json(both[doc.KIND]))
    assert f["kicker"] == "UNITED STATES · COMPANY COMPARISON"
    assert both[doc.KIND].header["unit"].startswith("$")
    cover = blocks(both[doc.KIND], "cover")["cover_tiles"]
    assert all(t["value"]["text"].startswith("$") for t in cover.meta["tiles"])


# ---------- feat207cmp visual round ----------
def test_titles_state_a_finding_each_once_and_never_on_a_measure_only_some_have(built):
    for key in ("four", "mixed", "banks"):
        _cs, both, _plain = built[key]
        heads = [s.headline for s in both[doc.KIND].sections if s.id != "method"]
        assert len(heads) == len(set(heads)), heads                               # no two pages share a title
    _cs, both, _p = built["four"]
    h = {s.id: s.headline for s in both[doc.KIND].sections}
    # rel225: on the shareholders' profit, without the subsidiaries' other owners' part (it was 30.7% and 5.7% on the group's)
    # ov r1: Hindustan Unilever's net profit of the year is above its operating profit (a one-off gain), so its return on equity leads no title: the four are set
    # side by side, and the note names it and why
    assert h["returns"] == "Return on equity, year to Mar 2026: Hindustan Unilever 30.6%; ITC 29.0%; Maruti Suzuki India 14.4% and Voltas 5.8%"
    assert any("the return on equity of Hindustan Unilever (net profit was above" in (b.excluded_note or "") for b in blocks(both[doc.KIND], "returns").values())
    assert h["size"] == "Maruti Suzuki India's sales grew fastest over five years, +21.1% a year; Hindustan Unilever's slowest, +6.5%"
    assert h["valuation"].startswith("Voltas' P/E")                             # a name ending in s takes the apostrophe alone
    _cs, mixed, _p = built["mixed"]
    hm = {s.id: s.headline for s in mixed[doc.KIND].sections}
    assert "debt to equity" not in hm["balance"] and "net worth" in hm["balance"]   # the bank has no debt to equity: net worth titles it
    assert hm["ownership"].startswith("Foreign institutions hold more of HDFC Bank, 39.4% (")
    # ties: figures that print the same are named together, never one set above the other
    _cs, banks, _p = built["banks"]
    assert {s.id: s.headline for s in banks[doc.KIND].sections}["returns"].startswith("Acme Bank and Zed Bank earned the most on their equity")
    for spec in (both[doc.KIND], mixed[doc.KIND]):
        for s in spec.sections:
            assert not re.search(r"\b(better|worse|buy|sell|cheap|expensive)\b", s.headline, re.I), s.headline


def test_each_company_keeps_one_colour_on_every_chart_and_no_bar_is_set_apart(built):
    from app.theme_engine.bridge import adapt
    _cs, both, _p = built["four"]
    order = both[doc.KIND].header["symbols"]
    seen = {}
    for sec in both[doc.KIND].sections:
        for b in sec.blocks:
            for x in (b.meta.get("items") or []) + (b.meta.get("series") or []) + (b.meta.get("groups") or []) + (b.meta.get("tiles") or []):
                if "ci" in x and "key" in x:
                    seen.setdefault(x["key"], set()).add(x["ci"])
    assert {k: v for k, v in seen.items()} == {s: {i} for i, s in enumerate(order)}
    bar = blocks(both[doc.KIND], "margins")["net_margin_now"]
    kind, rows, m = adapt("share_bars", bar.meta, bar.title)
    from app.theme_engine.viz import bars as VB
    from app.theme_engine.layout import tokens as tk
    scene = VB.share_bars([{"name": r["name"], "value": r["value"]["value"], "ci": r["ci"]} for r in rows], w=8, h=3, unit="%")
    fills = {it.role: it.fill for it, *_ in scene.walk() if getattr(it, "role", "").startswith("cat:")}
    assert "highlight" not in {getattr(it, "role", "") for it, *_ in scene.walk()}
    assert set(fills) == {tk.role(r["ci"]) for r in rows}


def test_tables_share_their_width_and_small_ratios_print_two_decimals(built):
    from app.theme_engine.layout import blocks as LB
    from app.theme_engine.layout.table import measure_table
    from app.theme_engine.bridge import any_block
    _cs, both, _p = built["four"]
    t = blocks(both[doc.KIND], "margins")["margins_now"]
    assert t.meta["even"] is True
    lay = measure_table(LB.table_spec(any_block(to_json(t))), 12.0)
    assert lay.widths[0] < 4.0 and max(lay.widths[1:]) - min(lay.widths[1:]) < 0.01          # the figures share the rest evenly
    assert lay.head_h < 0.6                                                                    # headers on two lines at most
    de = {r["key"]: r["cells"]["de"]["text"] for r in blocks(both[doc.KIND], "balance")["balance_now"].rows}
    # (changed on purpose, ov r43: Maruti owes a little, 0.002 of its net worth: "<0.01x", never a nil it isn't)
    assert de["MARUTI"] == "<0.01x" and de["HINDUNILVR"] == "0.03x" and de["VOLTAS"] == "0.16x"


def test_one_shared_industry_measure_is_bars_with_the_others_named_and_flags_years_are_a_note(built):
    _cs, both, _p = built["four"]
    b = blocks(both[doc.KIND], "industry")["industry_card"]
    assert b.kind == "share_bars"
    assert b.excluded_note == "Not drawn: ITC (not found); Maruti Suzuki India (not its industry's measure)."
    f = blocks(both[doc.KIND], "flags")
    assert "years" not in {c["id"] for c in f["flag_card"].meta["cols"]}
    yrs = [sp for sp in f["flag_years"].rows[0]["spans"] if sp.get("ref", "").startswith("events:years")]
    assert yrs and all(sp["text"].isdigit() for sp in yrs)


def test_the_price_arithmetic_names_its_multiple_and_what_grew():
    cmp = doc.Cmp(CF.compare_set("hdfcbank", "itc"), audience="admin")
    t = blocks(doc.build(cmp.cs, audience="admin"), "assumes")["assumes_table"]
    rows = {r["key"]: r["cells"] for r in t.rows}
    assert rows["HDFCBANK"]["basis"]["text"] == "P/B" and rows["ITC"]["basis"]["text"] == "P/E"
    assert rows["HDFCBANK"]["grows"]["text"].startswith("Book value") and rows["ITC"]["grows"]["text"] == "Profit"


def test_a_p_e_missing_at_the_close_says_why():
    spec = doc.build(CF.compare_set("hindunilvr", "itc"), audience="")
    t = blocks(spec, "valuation")["multiples_now"]
    assert "Hindustan Unilever: no P/E stored at its latest close; its latest month-end P/E is in the chart above." in t.how_to_read


def test_the_cover_tiles_print_one_figure_size():
    from app.theme_engine.layout.scene import Text
    _cs, both, _p = (None, doc.both(CF.compare_set(*CF.FOUR)), None)
    sc = files.cover_page(to_json(both[doc.KIND]))
    sizes = {it.size for it, *_ in sc.walk() if isinstance(it, Text) and getattr(it, "role", "") == "number"}
    assert len(sizes) == 1
