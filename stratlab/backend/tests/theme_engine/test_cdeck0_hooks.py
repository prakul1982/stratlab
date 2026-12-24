"""cdeck0 (company plan phase 0, section 3.2): the theme engine's additive hooks, so the company engine can reuse its documents, gates, best
version, known-issues notice and lens files with subject "company".

Each hook is checked two ways: through it, a company's model and DocSpec are read with the company's own resolver, keys and words; without
it (every theme caller), the theme's results are exactly as before (the same findings, keys, words and lens library; the golden diffs, run
separately, are zero)."""
from types import SimpleNamespace

import pytest

from app.company_engine import contracts as CK
from app.theme_engine import best, known_issues, store
from app.theme_engine.contracts import DocSpec
from app.theme_engine.docs import spec as S
from app.theme_engine.gates import consistency, design
from app.theme_engine.lens import library as L


# ---------- a company resolver with docs/refs.py's API (what company_engine/docs/refs.py will be) ----------
class UnknownRef(KeyError):
    pass


def company_refs(values: dict):
    """A refs module over a dict of {ref: value}: display prints the value with one decimal, as a formatter would."""
    def resolve(model, ref):
        if ref not in values:
            raise UnknownRef(ref)
        return SimpleNamespace(value=values[ref], kind="pct", state="ok")

    def display(model, ref):
        return f"{resolve(model, ref).value:.1f}%"

    def value(model, ref):
        try:
            return resolve(model, ref).value
        except UnknownRef:
            return None
    return SimpleNamespace(resolve=resolve, display=display, value=value, usable=lambda m, r: r in values, UnknownRef=UnknownRef,
                           COUNT_REFS={"peers": "co:peers:count"},
                           model_count=lambda model, key, v: int(values["co:peers:count"]) if key == "peers" else None)


def a_company():
    return CK.CompanyModel(header=CK.CompanyHeader(symbol="TCS", region="IN", name="Tata Consultancy Services Ltd"),
                           peers=CK.Peers(basis="industry:IT services", members=[CK.PeerMember(symbol="INFY", name="Infosys Ltd")]))


def a_spec(refs_module, tile_text="24.6%", count_text="5.0%"):
    tiles = S.visual("kpi_tiles", "tiles", "Returns", {"tiles": [{"label": "Return on equity", "value": {"text": tile_text, "ref": "co:TCS:roe"}}]},
                     "How to read: the latest year.")
    tab = S.table("t", "The years", [S.col("roe", "ROE", True)], [S.row("Mar 2026", {"roe": S.ref_cell(None, "co:TCS:roe", refs_module)})])
    return DocSpec(kind="company", theme_id="IN:TCS", sections=[S.section("margins", "margins", "Margins", [], [tiles, tab])],
                   counts={"peers": {"ref": "co:peers:count", "value": 5, "text": count_text}})


# ---------- docs/spec.py and gates/consistency.py: the refs module handed in ----------
def test_a_cell_and_the_counts_are_read_through_the_refs_module_handed_in():
    R = company_refs({"co:TCS:roe": 24.6, "co:peers:count": 5})
    assert S.ref_cell(None, "co:TCS:roe", R) == {"text": "24.6%", "ref": "co:TCS:roe", "value": 24.6, "kind": "pct", "state": "ok"}
    assert S.safe_cell(None, "co:TCS:nothing", R) == {"text": "–"}
    assert S.counts(None, R) == {"peers": {"ref": "co:peers:count", "value": 5, "text": "5.0%"}}
    with pytest.raises(UnknownRef):
        S.ref_cell(None, "co:TCS:nothing", R)


def test_a_company_spec_is_checked_through_its_own_resolver():
    R = company_refs({"co:TCS:roe": 24.6, "co:peers:count": 5})
    m = a_company()
    assert S.check(a_spec(R), m, R) == []
    bad = S.check(a_spec(R, tile_text="25.0%", count_text="6.0%"), m, R)
    assert {f.code for f in bad} == {"C1", "C4"}
    # the gate: docs/spec.check through the same resolver, and the gate's own reproduce check on the tile's "value" cell
    got = consistency.check(m, {"company": a_spec(R, tile_text="25.0%")}, refs_module=R)
    assert [f.code for f in got] == ["C1", "C2"] and got[0].refs == ["co:TCS:roe"]           # the tile against the table: C2 too
    assert consistency.check(m, {"company": a_spec(R)}, refs_module=R) == []
    # this gate's own counts (no docs/spec in the build) answer through the refs module's model_count
    resolver = consistency.Resolver(R)
    assert consistency.c4(m, "company", a_spec(R), resolver) == []
    assert consistency.c4(m, "company", {"counts": {"peers": {"value": 4}}}, resolver)[0].code == "C4"


def test_without_a_refs_module_a_themes_checks_are_exactly_as_before():
    from tests.theme_engine import r2b_fixtures as F
    from app.theme_engine.docs import analysis
    _, model = F.synthetic()[0]
    spec = analysis.build(model)
    assert S.check(spec, model) == S.check(spec, model, None)
    assert S.counts(model) == S.counts(model, None) and set(S.counts(model)) <= set(S.COUNT_REFS)
    assert consistency.check(model, {"analysis": spec}) == consistency.check(model, {"analysis": spec}, None, None)
    # the theme's resolver says no counts of its own: the model's layers and members answer, as before
    assert not hasattr(consistency.Resolver().refs, "model_count")


# ---------- contracts.py: the company kinds of DocSpec ----------
def test_a_docspec_may_be_a_company_deck_or_a_company_web_page_and_nothing_else_new():
    for k in ("web", "analysis", "guide", "company", "company_web", "compare", "compare_web"):          # feat207cmp: the comparison and its page
        assert DocSpec(kind=k, theme_id="x").kind == k
    with pytest.raises(Exception):
        DocSpec(kind="company_pdf", theme_id="x")
    from app.theme_engine import contracts as K
    assert set(K.json_schema()["DocSpec"]["properties"]["kind"]["enum"]) == {"web", "analysis", "guide", "company", "company_web", "compare",
                                                                                 "compare_web"}


# ---------- gates/design.py: D4's company range ----------
def _pg(body: int, appendix: int = 2):
    pages = [SimpleNamespace(kind="section", sections=["x"], section="x", title="", headline="") for _ in range(body)]
    pages += [SimpleNamespace(kind="appendix", sections=["appendix"], section="appendix", title="", headline="") for _ in range(appendix)]
    return SimpleNamespace(pages=pages)


def test_a_company_deck_has_a_body_of_16_to_26_pages():
    assert design.BODY_PAGES["company"] == (16, 26)
    # (changed on purpose, guide201: the guide's body range takes the explainer's pages, 12 to 22)
    assert design.BODY_PAGES["analysis"] == (22, 30) and design.BODY_PAGES["guide"] == (12, 22)          # the theme's
    assert [f.message for f in design.page_checks("company", [], _pg(20))] == []
    assert [f.message for f in design.page_checks("company", [], _pg(12))] == ["12 body pages, fewer than 16"]
    assert [f.message for f in design.page_checks("company", [], _pg(27))] == ["27 body pages, more than 26"]
    # the theme's documents: an analysis deck under its floor is a finding, a guide with no primer section is not, as before
    assert [f.message for f in design.page_checks("analysis", [], _pg(12))] == ["12 body pages, fewer than 22"]
    assert design.page_checks("guide", [], _pg(5)) == []


# ---------- best.py: the subject ----------
def _summ(p0=0, score=96):
    return {"counts": {"P0": p0, "P1": 0, "P2": 0}, "score": score, "grade": "F" if p0 else "A", "passed": not p0, "findings": []}


def test_a_companys_grades_and_last_good_build_are_kept_under_keys_no_theme_has():
    st = store.Store(store.MemoryBackend())
    best.remember(st, "IN", "tcs", "mk-theme", _summ())
    best.remember(st, "IN", "TCS", "mk-co", _summ(score=90), subject="company")
    assert best._memo_key("IN", "tcs") == ["serve-grades", "IN", "tcs"]                          # a theme's key, unchanged
    assert best._memo_key("IN", "TCS", "company") == ["serve-grades", "IN", "company:TCS"]
    assert best.graded(st, "IN", "tcs", "mk-theme")["score"] == 96 and best.graded(st, "IN", "tcs", "mk-co") is None
    assert best.graded(st, "IN", "TCS", "mk-co", subject="company")["score"] == 90
    assert best.graded(st, "IN", "TCS", "mk-co") is None                                         # never read as a theme's
    best.note_good(st, "IN", "TCS", "mk-co", _summ(score=90), subject="company")
    assert st.good("IN", "company:TCS")["model_key"] == "mk-co" and st.good("IN", "TCS") is None
    with pytest.raises(ValueError):
        best._memo_key("IN", "TCS", "fund")


def test_a_companys_last_good_build_is_read_as_a_company_model():
    st = store.Store(store.MemoryBackend())
    m = a_company()
    st.put_model("mk-old", CK.to_json(m))
    st.keep_good("IN", "company:TCS", "mk-old", {"grade": "A", "score": 97, "counts": {"P0": 0}})
    cand, model = best.good_candidate(st, "IN", "TCS", "mk-new", subject="company")
    assert cand["id"] == "good" and cand["model_key"] == "mk-old" and model == m
    assert best.good_candidate(st, "IN", "TCS", "mk-new") == (None, None)                        # a theme of that id has none


def test_a_company_without_its_switch_yet_records_nothing_and_raises_nothing(capsys):
    # (changed on purpose, rm199: there is no v1 candidate to ask about any more)
    best.record("IN", "TCS", {"served": "new"}, "TCS", subject="company")
    assert "served version not recorded" in capsys.readouterr().out


# ---------- known_issues.py: the subject ----------
def test_a_company_notice_says_its_checks_in_a_companys_words():
    summ = {"counts": {"P0": 3}, "findings": [
        {"code": "K1", "severity": "P0", "subject": "TCS", "message": "sales differ"},
        {"code": "C4", "severity": "P0", "subject": "company:counts:peers", "message": "peers"},
        {"code": "L1", "severity": "P0", "subject": "company:page 7", "message": "cut off"}]}
    names = known_issues.names_of(a_company(), "company")
    assert names == {"companies": {"TCS": "Tata Consultancy Services Ltd", "INFY": "Infosys Ltd"}, "layers": {}}
    n = known_issues.notice(summ, names, "v2", paged=True, subject="company")
    assert [(x["what"], x["where"]) for x in n["items"]] == [
        (known_issues.PLAIN_COMPANY["K1"], "Tata Consultancy Services Ltd"),
        (known_issues.PLAIN_COMPANY["C4"], "The company deck: its company counts"),
        (known_issues.PLAIN_COMPANY["L1"], "The company deck: page 7")]
    assert n["line"] == "Under review: 3 known issues, listed on the last page"
    v1 = known_issues.notice({"counts": {"P0": 2}, "findings": [{"code": "L3 x", "severity": "P0", "subject": "page 3"},
                                                               {"code": "L3 x", "severity": "P0", "subject": "page 5"}]}, None, "v1",
                             subject="company")
    assert v1["items"][0]["where"] == "Pages 3 and 5 of the company deck"
    # the same findings for a theme: its words, as before
    t = known_issues.notice(summ, {"companies": {"TCS": "Tata Consultancy Services Ltd"}}, "v2")
    assert t["items"][0]["what"] == known_issues.OTHER and t["items"][1]["what"] == known_issues.PLAIN["C4"]
    assert known_issues.names_of(None, "company") == {"companies": {}, "layers": {}}


BANNED = ("fraud", "fraudulent", "manipulation", "siphon", "diversion", "scam", "shady", "suspicious", "cooked", "window dressing", "red flag",
          "governance failure", "risky management", "avoid", "sell", "buy", "target", "undervalued", "overvalued", "cheap", "expensive",
          "fair value", "upside", "downside target")


@pytest.mark.parametrize("code", sorted(known_issues.PLAIN_COMPANY))
def test_every_company_sentence_is_calm_names_no_code_and_uses_no_banned_word(code):
    import re
    text = known_issues.PLAIN_COMPANY[code]
    assert text.endswith(".") and code not in text.split() and not any(w in text.lower() for w in ("error", "wrong!", "danger", "urgent"))
    assert not [w for w in BANNED if re.search(rf"\b{w}\b", text.lower())]


def test_the_company_wording_covers_the_plans_k_x_and_s_codes():
    want = {f"K{i}" for i in range(1, 11)} | {f"X{i}" for i in range(1, 10)} | {f"S{i}" for i in range(1, 5)}
    assert want <= set(known_issues.PLAIN_COMPANY)
    assert not ({c for c in known_issues.PLAIN if c[0] in "KXS"})                 # the theme's wording gained nothing


# ---------- lens/library.py: the additive "company" block ----------
def test_the_lens_library_loads_as_before_and_gives_each_family_the_default_company_block():
    L.load.cache_clear()
    # (changed on purpose, lens200: seven new lens families, oil and gas, ports, logistics, exchanges and brokers, asset managers, retail
    # and e-commerce, film exhibition)
    # (changed on purpose, rel213: medical devices apart from hospitals)
    # (changed on purpose, rel217: paper and packaging, which was read as telecom operators by the word "fibre")
    assert len(L.load()) == 33
    assert all(L.problems(d, f) == [] for f, d in L.load_raw().items())
    # owner, 16 Dec (cdeck2a): every family now has its own block (cement leads with EV/EBITDA), so the default is checked on a family
    # with no lens file
    b = L.company_block("no_such_family")
    assert b == {"valuation_basis": "pe", "pages": [], "skip": [], "flags_skip": [], "flags_extra": [], "peer_scatter": ["ev_ebitda", "sales_growth"]}
    assert L.company_block("cement") == {"valuation_basis": "ev_ebitda", "pages": [], "skip": [], "flags_skip": [], "flags_extra": ["cwip_stuck"],
                                        "peer_scatter": ["ev_ebitda", "ebitda_margin"]}
    b["pages"].append("lens")
    assert L.COMPANY_DEFAULT["pages"] == []                                       # never shared
    assert L.company_block("no_such_family")["valuation_basis"] == "pe"


def test_a_company_block_is_checked_when_a_lens_file_has_one(monkeypatch):
    raw = L.load_raw()
    good = {"valuation_basis": "pb", "pages": ["lenders_quality", "lenders_funding", "lenders_capital"],
            "skip": ["working_capital", "cash", "capex", "balance"], "flags_skip": ["inventory_days", "receivable_days", "cwip_age", "cfo_to_profit"],
            "flags_extra": ["gnpa_rise", "credit_cost_rise"], "peer_scatter": ["pb", "roe"]}
    assert L.problems({**raw["banks.json"], "company": good}, "banks.json") == []
    monkeypatch.setattr(L, "load_raw", lambda: {**raw, "banks.json": {**raw["banks.json"], "company": good}})
    assert L.company_block("banks")["valuation_basis"] == "pb" and L.company_block("banks")["peer_scatter"] == ["pb", "roe"]
    bad = {"valuation_basis": "fair", "pages": ["lens", "nowhere"], "skip": ["lens"], "flags_extra": ["Bad Id"], "peer_scatter": ["pb"],
           "colour": "red"}
    probs = L.company_problems(bad, "banks")
    assert len(probs) == 6 and any("unknown key 'colour'" in p for p in probs) and any("valuation basis" in p for p in probs)
    assert L.company_problems("pb", "banks") == ["banks: the company block is not an object"]
