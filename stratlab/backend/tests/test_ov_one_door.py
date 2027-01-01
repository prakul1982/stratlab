"""ov252 (the owner, December 2026: "ONE DOOR"): no deck, guide, workbook, comparison, list or brief leaves the server without the last check of
app/engine_door, a kept copy as much as a new one, and a way out that skips it fails here."""
import ast
import json
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from app import engine_door as D
from app import engine_watch
from app.company_engine import serve as CS
from app.company_engine.compare import serve as CMP
from app.theme_engine.contracts import Finding, to_json
from app.theme_engine.layout.scene import Scene
from tests.company_engine import compare_fixtures as CF

APP = Path(D.__file__).parent
FRONT = APP.parent.parent / "frontend"

# the files that are a person's own records or a page's machinery, no research of ours: what each is
OWN = {"doc_search.py": "a list of filings' addresses", "money_itr.py": "a person's tax schedules", "money_us_routes.py": "a person's foreign holdings",
       "money_networth.py": "a person's net worth", "money_calendar.py": "a calendar"}
MAIN_OWN = {"got[0]": "an index's public list of members (Release 266)", "my-data.json": "a person's own data", '{name}.json"': "a person's notebook", "trades_csv(exp)": "a person's test's trades", "tax_export.to_": "a person's tax report",
            "fixtures.pack": "prices for a test", "tax_calendar": "a calendar"}
FILES = ("application/pdf", "openxmlformats", "text/csv", "application/zip", "application/gzip", "application/octet-stream")


def _calls():
    for p in sorted(APP.rglob("*.py")):
        text = p.read_text(encoding="utf-8")
        if "Response" not in text:
            continue
        for n in ast.walk(ast.parse(text)):
            if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")).endswith("Response"):
                yield p.relative_to(APP).as_posix(), "\n".join(text.split("\n")[n.lineno - 1:n.end_lineno])


# ---------- the ways out ----------
def test_every_file_of_ours_leaves_by_the_door():
    """A new route that makes a file's response itself is named here: send it with engine_door.answer (or, when it is a person's own record, say so
    in OWN)."""
    out = []
    for path, src in _calls():
        if not (any(x in src for x in FILES) or "attachment" in src) or path == "engine_door.py":
            continue
        if path in OWN or path == "main.py" and any(x in src for x in MAIN_OWN):
            continue
        out.append(f"{path}: {src[:110]}")
    assert out == []


def test_the_renderers_are_called_only_by_what_checks_the_file():
    """What draws a deck or writes a workbook is called only where its result is checked and given its slip."""
    may = {"theme_engine/files.py", "company_engine/serve.py", "company_engine/compare/serve.py", "theme_engine/rollup_view.py", "xray_pdf.py"}
    for p in sorted(APP.rglob("*.py")):
        text, rel = p.read_text(encoding="utf-8"), p.relative_to(APP).as_posix()
        for n in ast.walk(ast.parse(text)) if any(x in text for x in ("files.draw", "pdf.render", "pptx.render", "pages_of(", "workbook.to_bytes")) else ():
            if isinstance(n, ast.Call) and ast.unparse(n.func) in ("files.draw", "pdf.render", "pptx.render", "files.pages_of", "workbook.to_bytes"):
                assert rel in may, f"{rel}: line {n.lineno}"
                assert "engine_door" in text


def test_every_page_of_an_engine_is_cleared():
    """What makes a web page's document ("docspec_web") clears it by the door."""
    makers = {"theme_engine/serve_web.py", "company_engine/serve.py", "company_engine/compare/serve.py"}
    for p in sorted(APP.rglob("*.py")):
        text, rel = p.read_text(encoding="utf-8"), p.relative_to(APP).as_posix()
        if "docspec_web" not in text:
            continue
        made = any(isinstance(n, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "docspec_web" for k in n.keys) for n in ast.walk(ast.parse(text)))
        assert not made or rel in makers, rel
    for rel in makers:
        assert ".cleared(" in (APP / rel).read_text(encoding="utf-8")


def test_the_site_holds_no_deck_of_its_own():
    """A deck kept as a file of the site passes no check and is never made again: its old address leads to the sample deck."""
    got = [p.name for p in (FRONT / "public").rglob("*") if p.suffix.lower() in (".pdf", ".pptx", ".xlsx", ".csv")]
    assert got == []
    there = {x["source"]: x["destination"] for x in json.loads((FRONT / "vercel.json").read_text())["redirects"]}
    assert there["/decks/india-defence.pdf"] == "/sample-deck.pdf"


# ---------- the slip ----------
def test_a_file_with_no_slip_is_not_sent_and_admin_is_told(monkeypatch):
    told = []
    monkeypatch.setattr(engine_watch, "missing", lambda *a, **k: told.append(a))
    with pytest.raises(D.NotChecked) as e:
        D.answer(b"%PDF nobody checked", "application/pdf", "x.pdf")
    assert e.value.status_code == 503 and "being checked" in e.value.detail["message"] and "No download was used up" in e.value.detail["message"] and len(told) == 1
    r = D.answer(D.checked(b"%PDF checked"), "application/pdf", "x.pdf", {"Cache-Control": "no-store"})
    assert r.body == b"%PDF checked" and r.headers["content-disposition"] == 'attachment; filename="x.pdf"' and r.headers["cache-control"] == "no-store"


def test_a_kept_copy_is_taken_only_when_todays_checks_passed_that_very_file(monkeypatch):
    body = D.checked(b"%PDF kept")
    slip = D.slip_of(body)
    D._slips.clear()                                       # a restart
    assert D.admit(b"%PDF kept", slip) == b"%PDF kept" and D.has_slip(b"%PDF kept")
    assert D.admit(b"%PDF changed", slip) is None and D.admit(b"%PDF kept", None) is None
    monkeypatch.setattr(D, "VERSION", D.VERSION + 1)       # a release with other checks
    assert D.admit(b"%PDF kept", slip) is None and not D.has_slip(b"%PDF kept")


def test_the_slips_are_bounded():
    for i in range(D.SLIPS + 50):
        D.checked(f"file {i}".encode())
    assert len(D._slips) == D.SLIPS and not D.has_slip(b"file 0") and D.has_slip(f"file {D.SLIPS + 49}".encode())


# ---------- what is found ----------
@pytest.mark.parametrize("t", ["Revenue of $0", "₹0.0 crore", "margin 12%†", "margin nan%", "None", "No companies are placed here.", "undefined"])
def test_what_no_reader_may_be_shown_is_found(t):
    assert D.words_fault(t)


@pytest.mark.parametrize("t", ["$0.3 m", "₹0.05 crore", "<$0.1 m", "None of the three reports it", "a 0% rate", "No company here has debt", "Section 80C"])
def test_ordinary_words_are_not(t):
    assert D.words_fault(t) is None


def test_our_own_words_neither_recommend_nor_name_a_supplier():
    assert D.ours_fault("A strong buy at this price") and D.ours_fault("The target price is ₹400") and D.ours_fault("Its shares look undervalued")
    assert not D.ours_fault("It buys and sells used cars") and not D.ours_fault("It holds 12% of the market")


def test_a_table_of_dashes_is_found():
    spec = {"sections": [{"id": "s", "blocks": [{"id": "t", "kind": "table", "columns": [{"id": "n"}, {"id": "v", "numeric": True}],
                                                 "rows": [{"cells": {"n": "A", "v": "–"}}, {"cells": {"n": "B", "v": "n.a."}}]}]}]}
    assert [f.code for f in D.spec_faults("analysis", spec)] == ["Z2"]
    spec["sections"][0]["blocks"][0]["rows"][1]["cells"]["v"] = "3%"
    assert D.spec_faults("analysis", spec) == []


def _page(*texts, role="body") -> Scene:
    sc = Scene(10, 5)
    for i, t in enumerate(texts):
        sc.text(0, i * 0.4, 9, t, 12, role=role)
    sc.meta.update({"section": "s"})
    return sc


def test_a_number_on_a_page_that_its_document_does_not_hold_is_found():
    spec = {"sections": [{"id": "s", "blocks": [{"rows": [{"v": "₹1,234 crore"}, {"v": "5.5%"}]}]}]}
    assert D.page_faults("analysis", [_page("Sales of ₹1,234 crore, up 5.5%")], spec) == []
    got = D.page_faults("analysis", [_page("Sales of ₹1,243 crore")], spec)
    assert [(f.code, f.subject) for f in got] == [("Z4", "analysis:page 0")]
    assert D.page_faults("analysis", [_page("2000", role="tick")], spec) == []          # a chart's own scale
    assert D.page_faults("analysis", [_page("1", "2", "3", "4")], spec) == [] and D.page_faults("analysis", [_page("1", "2", "4")], spec)          # numbered steps
    spec["sections"][0]["blocks"][0]["dots"] = [{"group": "A"}] * 56 + [{"group": "B"}] * 7
    assert D.page_faults("analysis", [_page("5.5% (n=56)")], spec) == [] and D.page_faults("analysis", [_page("5.5% (n=55)")], spec)


# ---------- what happens then ----------
def _doc(*ids):
    return {"sections": [{"id": i, "title": i.title(), "blocks": []} for i in ids]}


def _bad(*ids, code="C1", sev="P0"):
    return lambda ds: [Finding(code=code, severity=sev, subject=f"analysis:{i}/chart", message="wrong") for i in ids
                       if any(s["id"] == i for s in ds["analysis"]["sections"])]


TEN = ("cover", "a", "b", "c", "d", "e", "f", "g", "h", "method")


def test_a_faulty_section_is_left_out_and_said():
    got = D.cleared({"analysis": _doc(*TEN)}, _bad("b"))
    assert [s["id"] for s in got.docs["analysis"]["sections"]] == [x for x in TEN if x != "b"]
    n = D.said(None, got.left["analysis"], "analysis")
    assert n["count"] == 1 and "“B” is left out" in n["items"][0]["what"] and "left out" in n["line"]
    assert D.own_notice(n, "guide") is None and D.own_notice(n, "analysis") == n


@pytest.mark.parametrize("ids", [("cover",), ("method",), ("a", "b", "c")])
def test_a_fault_in_what_a_deck_needs_or_in_too_much_of_it_refuses_the_file(ids):
    with pytest.raises(D.Refused):
        D.cleared({"analysis": _doc(*TEN)}, _bad(*ids))


def test_a_fault_in_no_section_refuses_the_file_and_a_small_one_does_not():
    with pytest.raises(D.Refused):
        D.cleared({"analysis": _doc(*TEN)}, lambda ds: [Finding(code="F10", severity="P0", subject="theme:revenue:sum", message="x")])
    assert D.cleared({"analysis": _doc(*TEN)}, _bad("b", code="D4", sev="P1")).left == {}
    assert list(D.cleared({"analysis": _doc(*TEN)}, _bad("b", code="L3", sev="P1")).left) == ["analysis"]        # a word in two pieces is never served


# ---------- the real files ----------
@pytest.fixture(scope="module")
def maruti():
    return CF.golden("maruti")


def test_a_companys_deck_with_a_wrong_figure_is_drawn_without_that_page(maruti):
    js = CS.document_json(maruti)
    left = []
    whole = CS.draw(maruti, js, "pdf", "t", None, None, left.extend)
    assert D.has_slip(whole) and left == []
    sec, cell = next((s, c) for s in js["sections"] if s["id"] not in D.NEEDED for b in s["blocks"] if b.get("kind") == "table" for r in b.get("rows") or []
                     for c in (r.get("cells") or r).values() if isinstance(c, dict) and c.get("ref") and any(ch.isdigit() for ch in c.get("text") or ""))
    cell.update(text="987,654", value=None)          # (a figure without its value: what the model's gate alone reads; with one, its line goes alone: test_adds_up)
    cut = CS.draw(maruti, js, "pdf", "t", None, None, left.extend)
    assert [x["id"] for x in left] == [sec["id"]] and D.has_slip(cut) and cut != whole


def test_a_comparison_is_checked_before_it_is_drawn(monkeypatch):
    from app.company_engine.compare import doc
    cs = CF.compare_set(*CF.PAIR)
    CS._files.clear()
    assert D.has_slip(CMP.file_of(cs, "pdf"))
    CS._files.clear()
    monkeypatch.setattr(doc, "check", lambda spec, cs: [Finding(code="C1", severity="P0", subject="compare:cover", message="wrong")])
    told = []
    monkeypatch.setattr(engine_watch, "refused", lambda *a, **k: told.append(a))
    picked = lambda sym: CS.Picked(None, cs.model(sym) if hasattr(cs, "model") else dict(zip(cs.order, cs.models))[sym], {}, "new", None)          # noqa: E731
    got = CMP.v2_file("IN", list(cs.order), "pdf", {}, picker=picked)
    assert isinstance(got, CS.Final) and got.status == 503 and "No download was used up" in got.message and told


def test_a_workbook_is_read_back_from_the_finished_file(maruti):
    from app.company_engine.docs import workbook
    body = workbook.to_bytes(maruti)
    needs = CS.workbook_holds(maruti)
    assert needs and D.workbook(body, needs) == []
    assert [f.code for f in D.workbook(body, [("sales", 123456789.1)])] == ["Z7"]
    assert D.workbook(body, needs, [maruti.header.name.swapcase()]) == []              # a name filed in capitals is on the sheet
    assert [f.code for f in D.workbook(body, needs, ["Nobody Knows Ltd"])] == ["Z7"]
    out = BytesIO()
    with zipfile.ZipFile(BytesIO(body)) as a, zipfile.ZipFile(out, "w") as b:
        for n in a.namelist():
            x = a.read(n)
            b.writestr(n, x.replace(b"<v>", b"<v>nan</v><v>", 1) if n == "xl/worksheets/sheet1.xml" else x)
    assert any(f.code == "Z6" for f in D.workbook(out.getvalue()))


def test_a_list_with_no_number_in_a_cell_is_refused():
    assert D.table(b"a,b", [["A", 1.5], ["B", None]], "list") == b"a,b" and D.has_slip(b"a,b")
    for bad in ([["A", float("nan")]], [["A", "None"]], []):
        with pytest.raises(D.Refused):
            D.table(b"c,d", bad, "list")
    with pytest.raises(D.Refused):
        D.finite({"rows": [{"share": float("inf")}]}, "xray")


# ---------- the older copies ----------
@pytest.fixture(scope="module")
def theme():
    from tests.theme_engine.golden_model import golden_model
    from tests.theme_engine.r2b_fixtures import golden_slugs
    return golden_model(next(s for s in golden_slugs() if "cement" in s or "defence" in s))[2]


def _entry(model, check="an earlier release's"):
    from app.theme_engine import serve_web
    from app.theme_engine.store import MemoryBackend, Store
    store = Store(MemoryBackend())
    store.put_model("m1", to_json(model))
    page = serve_web.page(model)
    assert page["report"].counts["P0"] == 0 and page["left"] == []
    return store, {"dive": {"engine_key": "m1", "docspec_web": page["docspec_web"], "scenes": page["scenes"]}, "built": 1.0, "check": check}


def test_a_kept_page_of_earlier_checks_is_checked_once_and_then_says_so(theme, monkeypatch):
    from app.theme_engine import served
    from app.theme_engine.gates import run
    store, entry = _entry(theme)
    served._unfit.clear()
    looked = []
    real = run.run_docs
    monkeypatch.setattr(run, "run_docs", lambda *a, **k: looked.append(1) or real(*a, **k))
    assert served.fit("IN", "t", entry, store=store) and entry["check"] == D.check_key()
    assert served.fit("IN", "t", entry, store=store) and len(looked) == 1


def test_a_kept_page_that_fails_todays_checks_is_not_served(theme):
    from app.theme_engine import served
    store, entry = _entry(theme)
    served._unfit.clear()
    entry["dive"]["docspec_web"]["sections"][1]["title"] = "A strong buy"
    assert not served.fit("IN", "t", entry, store=store) and not served.fit("IN", "t", entry, store=store)
    assert not served.fit("IN", "t", {**entry, "dive": {**entry["dive"], "engine_key": "gone"}, "built": 2.0}, store=store)          # its model is not kept any more


def test_a_themes_page_with_a_faulty_section_is_served_without_it(theme, monkeypatch):
    from app.theme_engine import serve_web
    real = D.spec_faults
    victim = [s["id"] for s in serve_web.page(theme)["docspec_web"]["sections"] if s["id"] not in D.NEEDED][3]
    monkeypatch.setattr(D, "spec_faults", lambda k, d: real(k, d) + [D._f("Z1", f"{k}:{victim}", "wrong") for s in d["sections"] if s["id"] == victim and k == "web"])
    got = serve_web.page(theme)
    assert [x["id"] for x in got["left"]] == [victim] and got["report"].counts["P0"] == 0 and any(f.code == "Z0" for f in got["report"].findings)
    assert victim not in [s["id"] for s in got["docspec_web"]["sections"]]


@pytest.mark.parametrize("kind", ["web", "analysis", "guide"])
def test_a_wrong_figure_in_any_of_a_themes_documents_costs_its_page_and_not_the_theme(theme, kind):
    from app.theme_engine import serve_web
    docs = {k: serve_web._json(fn(theme)) for k, fn in serve_web.doc_builders({}, None).items()}
    sec, cell = next((s, c) for s in docs[kind]["sections"] if s["id"] not in D.NEEDED for b in s["blocks"] if b.get("kind") == "table" for r in b.get("rows") or []
                     for c in (r.get("cells") or r).values() if isinstance(c, dict) and c.get("ref") and any(ch.isdigit() for ch in c.get("text") or ""))
    cell.update(text="987,654", value=None)          # (what the model's gate alone reads; with a value its line goes alone: test_adds_up)
    got, left, rep = serve_web.cleared(theme, docs, paged=("analysis", "guide"))
    assert [x["id"] for x in left[kind]] == [sec["id"]] and rep.counts["P0"] == 0 and set(left) == {kind}


def test_the_last_good_build_is_graded_again_by_todays_checks_before_it_is_served(theme):
    from app.theme_engine import best, switch
    store, _ = _entry(theme)
    store.keep_good("IN", "t", "m1", {"grade": "A", "score": 100, "counts": {"P0": 0}, "passed": True, "gates_v": 1})
    cand, _m = best.good_candidate(store, "IN", "t", "", ({}, None), again=False)
    assert cand["gates_v"] == 1                                        # the new build passes: this one is not served, nor graded
    cand, _m = best.good_candidate(store, "IN", "t", "", ({}, None))
    assert cand["gates_v"] == best._gates_now() and not best.p0(cand)
    wrong = lambda model, a, p: switch.doc_gate(model.model_copy(update={"aggregates": {}}), a, p)          # noqa: E731
    store.keep_good("IN", "u", "m1", {"grade": "A", "score": 100, "counts": {"P0": 0}, "passed": True, "gates_v": 1})
    cand, _m = best.good_candidate(store, "IN", "u", "", ({}, None), gate=wrong)
    assert best.p0(cand) and best.choose([cand])["served"] is None


def test_a_total_that_its_companies_do_not_give_is_found(theme):
    from app.theme_engine.gates.figures import f10
    assert f10(theme) == []
    a = theme.aggregates["theme:revenue:sum"]
    got = f10(theme.model_copy(update={"aggregates": {**theme.aggregates, a.id: a.model_copy(update={"value": a.value * 1.01})}}))
    assert [(f.code, f.subject) for f in got] == [("F10", a.id)]


def test_an_amount_of_nothing_is_said_so():
    from app.theme_engine.docs import fmt
    assert [fmt.inr_cr(x) for x in (0, 0.04, 0.4)] == ["nil", "₹0.04 cr", "₹0.4 cr"] and [fmt.usd_m(x) for x in (0, 0.04)] == ["nil", "$0.04 m"]          # (changed on purpose, 30 Dec 2026: "sales of <$0.1 m" stood in sentences)


def test_a_line_filed_as_nil_is_no_step_of_the_bridge():
    got = next(b for s in CS.document_json(CF.golden("hdfclife"))["sections"] for b in s["blocks"] if b.get("id") == "where_sales_went")["meta"]["steps"]
    assert "Interest paid" not in [x["name"] for x in got] and all(x["value"] for x in got)


def test_the_method_page_says_why_a_company_is_read_as_of_its_family_in_a_readers_words():
    from app.company_engine.docs.sections.closing import _said
    assert _said("theme 'Insurance', layer 'Life insurance underwriters' (name says 'insur', theme says 'Insur')") == " (“Insurance”, its part “Life insurance underwriters”)"
    assert _said("industry 'Cement & Cement Products' (industries.json)") == ", “Cement & Cement Products”"
    assert _said("its own description says 'makes cars'") == ", which says “makes cars”"
    for slug in ("hdfclife", "tcs", "msft"):
        page = json.dumps(next(s for s in CS.document_json(CF.golden(slug))["sections"] if s["id"] == "method"), ensure_ascii=False)
        assert "says '" not in page and ".json" not in page and "layer '" not in page


def test_names_in_a_sentence_keep_the_capitals_that_are_theirs():
    from app.company_engine.docs.sections.lens import none_words
    said = none_words([{"name": n} for n in ("US share of revenue", "India formulations growth", "R&D / revenue", "Occupancy", "Net interest margin")])
    assert "(US share of revenue, India formulations growth, R&D / revenue, occupancy, net interest margin)" in said


def test_a_row_of_the_method_page_is_named_once():
    from app.company_engine.docs.sections import closing
    m = CF.golden("tcs")
    g = m.data_gaps[0].model_copy(update={"section": "assumes", "what": "What the price assumes: today's P/E is not stated"})
    table = next(b for b in closing.method(closing.Ctx(m.model_copy(update={"data_gaps": [g]}))).blocks if b.id == "gaps")
    row = next(r for r in table.rows if r["key"].startswith("gap:assumes")) if isinstance(table.rows[0], dict) else next(r for r in table.rows if r.key.startswith("gap:assumes"))
    cells = row["cells"] if isinstance(row, dict) else row.cells
    assert cells["where"]["text"] == "What the price assumes" and cells["what"]["text"].startswith("Today's P/E is not stated")


def test_a_trade_filed_with_no_price_has_no_value():
    from app.company_engine.figures.trades import trade_of
    row = {"kind": "insider", "side": "sold", "date": "2026-08-25", "who": "A", "value": 0, "qty": 10}
    assert trade_of(row, "IN").value is None and trade_of({**row, "value": 400}, "IN").value == 4e-05


def test_an_older_deck_is_given_only_when_it_passes(theme, monkeypatch):
    """The served version's own deck fails: the last good build's is drawn when it passes today's checks, else none (the route then says so)."""
    from app.theme_engine import best, files
    store, entry = _entry(theme)
    monkeypatch.setattr(files, "_drawable", lambda model, kind, about, primer, prices=None: iter([(model, files.document(model, kind, about, primer))]))
    from app.theme_engine import serve
    monkeypatch.setattr(serve, "words_for", lambda *a, **k: ({}, None))
    args = ("analysis", "pdf", "IN", "T", {"sector": "T"}, entry["dive"], {"id": "u"})
    assert D.has_slip(files.file_for(*args, store=store, readers=(None,)))
    real, n = files.checked_pages, []

    def first_fails(model, *a, **k):
        n.append(1)
        if len(n) == 1:
            raise D.Refused([D._f("Z1", "analysis:cover", "wrong")])
        return real(model, *a, **k)
    monkeypatch.setattr(files, "checked_pages", first_fails)
    monkeypatch.setattr(best, "good_candidate", lambda *a, **k: ({"counts": {"P0": 1}}, theme))
    assert files.file_for(*args, store=store, readers=(None,)) is None
    n.clear()
    monkeypatch.setattr(best, "good_candidate", lambda *a, **k: ({"counts": {"P0": 0}}, theme))
    assert D.has_slip(files.file_for(*args, store=store, readers=(None,)))


# ---------- the portfolio X-ray and its PDF ----------
def _xray(level="pro"):
    from app import xray as X, xray_line as L
    from tests import test_ov_xray as T
    long = "A Company With A Really Rather Long Name For One Line Of A Page (Formerly Another Company) Limited"
    view = {"rows": T.VIEW["rows"] + [{**T.VIEW["rows"][0], "symbol": f"S{i}", "name": f"{long} {i}", "sector": f"A sector with a long name of its own, number {i}"} for i in range(9)], "usd_inr": 90.0}
    x = {**T.built("nifty50,gold,metal,fd", 7.0, level, view=view), "plan": "Basic", "plan_pro": "Pro", "flags_themes": None}
    return x, L.against(level, view, T.ITEMS, {}, T.TRADES, T.DIVS, T.charts, now="2026-06-01", vs="nifty50,gold,metal,fd", fd=7.0), X


@pytest.mark.parametrize("level,show", [("pro", "value"), ("free", "gain"), ("basic", "pct")])
def test_the_xrays_report_passes_the_last_check_with_long_names_and_a_holding_held_only_through_a_fund(level, show):
    from app import xray_pdf as P
    x, line, _ = _xray(level)
    h = x["concentration"]["holdings"][0]
    h.update(direct=0.0, via=[{"fund": "A fund", "value": h["value"]}])
    pages = P.pages(x, line, order=["nifty50", "gold"], show=show, picked="India.")
    assert D.report(pages, [x, line], P.made_here(x)) == [] and D.has_slip(P.render(x, line, order=["nifty50", "gold"], show=show))
    assert "₹0" not in "".join(" ".join(getattr(it, "lines", [])) for sc in pages for it, *_ in sc.walk() if getattr(it, "role", "") != "tick")


def test_a_wrong_figure_in_the_xray_is_refused_and_the_alert_names_no_figure_of_the_persons():
    from app import xray_pdf as P
    x, line, _ = _xray()
    pages = P.pages(x, line, order=["nifty50"], picked="India.")
    pages[1].text(1, 1, 3, "₹98,76,543", 9)
    got = D.report(pages, [x, line], P.made_here(x))
    assert "Z4" in {f.code for f in got} and "98,76" not in " ".join(f.message for f in got)
    for spoil in (lambda y: y["concentration"]["top5"].update(value=y["concentration"]["top5"]["value"] + 500), lambda y: y["mix"]["sector"][0].update(pct=99.0),
                  lambda y: next(i for i in y["xirr"]["india"]["index"] if i["gap_pp"] is not None).update(gap_pp=55.5), lambda y: y["concentration"].update(total=float("nan"))):
        y, line, _ = _xray()
        spoil(y)
        with pytest.raises(D.Refused):
            P.render(y, line, order=["nifty50"])


# ---------- ov252, step 5: what the replay of every saved theme and company found ----------
def test_a_deck_with_no_figure_of_any_company_is_not_given_out():
    count, money = {"text": "101", "ref": "theme:members:count"}, {"text": "₹5 cr", "ref": "co:TCS:revenue"}
    spec = lambda *cells: {"sections": [{"id": "a", "blocks": [{"id": "b", "meta": {"tiles": list(cells)}}]}]}          # noqa: E731
    assert [f.code for f in D.figureless("analysis", spec(count, {"text": "3", "ref": "model:listed:x"}))] == ["Z2"]
    assert not D.figureless("analysis", spec(count, money)) and not D.figureless("guide", spec(count)) and not D.figureless("analysis", spec())


def test_a_name_of_one_long_word_is_never_drawn_in_two_pieces_beside_or_in_its_circle():
    """"Therapeutic" / "sMD" took the peers page out of a deck."""
    from app.theme_engine.viz import bold_company as B
    for name in ("TherapeuticsMD", "Internationalbiopharmaceuticals", "Bio Pharmaceuticalsinternational"):
        for size in (1, 60, 400, 2000):
            pts = [{"name": n, "x": x, "y": y, "size": s, "display_x": f"{x}%", "display_y": f"{y}x", **({"me": True} if n == "Me" else {})}
                   for n, x, y, s in (("Me", 10, 12, 900), (name, 22, 25, size), ("Other", 5, 30, 300), ("Fourth", 15, 8, 100))]
            for w in (4.4, 7.2, 12.1):
                sc = B.peer_circles(pts, w=w, h=4.6)
                assert not sc.cut, (name, size, w, sc.cut)


def test_the_turn_a_long_table_counts_in_its_own_titles_is_its_pages_to_say():
    """ov266: "Every company counted, with its figures (7 of 11)": no document holds the 7, and eleven pages of companies left three decks for it. It is true where the
    pages are as many as it says, each in its turn; a count that is not, and any other number of a title, is still found."""
    spec = {"sections": [{"id": "s", "blocks": [{"rows": [{"v": "₹1,234 crore"}]}]}]}
    run = lambda *ks, of=3, name="Every company": [_page(f"{name} ({k} of {of})", role="title") for k in ks]          # noqa: E731
    found = lambda pages: [f.message.split(" ")[0] for f in D.page_faults("analysis", pages, spec)]          # noqa: E731
    assert found(run(1, 2, 3)) == []
    assert found(run(1, 2)) == ["1", "2"] and found(run(1, 3, 3)) == ["1", "3", "3"] and found(run(1, 2, 3, of=4)) == ["1", "2", "3"]
    assert found(run(1, 2, 3, name="All 57 companies")) == ["57", "57", "57"]
    assert found([_page("Every company (1 of 1)")]) == ["1"]          # words of the page, no title
