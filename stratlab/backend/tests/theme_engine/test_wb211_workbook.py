"""wb211 (the owner, 24 Dec, of the Automotive theme's Excel file: "this excel is like what exactly?"): a theme's workbook is made from the
model its deck and page are served from (theme_engine/docs/workbook.py). The file before it was a dump of the page's older dive: 63 large
component makers beside the deck's 70, a median P/E of 30.7x beside 25.9x, an empty sheet, no cover, no formula. Checked here:
- every figure of the parts is a live formula whose stored result prints as the deck prints it, id by id (docs/refs.display), on real
  themes: an Indian maker's, an Indian lender's and a US one; LibreOffice, where installed, works them out to the same answers;
- a figure the medians leave out is words in its cell; "Counted" set to No takes a company out; the filter's row follows the rows shown;
- no sheet is empty, none is "What changed", and no word of our own workings is printed;
- a parent and its listed subsidiary, and a conglomerate counted by a segment, give the model's totals;
- the route answers as the deck's does: made from the served model, 503 with no version that passes, 202 while its page is being made."""
import io
import json
import re
import zipfile
from datetime import date
from functools import lru_cache
from statistics import median

import openpyxl  # noqa: E402  (the test reader only: the CI installs it beside pytest, tests.yml; the app writes with xlsx_book)
import pytest

from app import xlsx_book as X
from app.theme_engine import files
from app.theme_engine.contracts import Company, LayerDef, Membership, MembershipDecision, Parent, Segment
from app.theme_engine.docs import fmt
from app.theme_engine.docs import refs as R
from app.theme_engine.docs import workbook as W
from app.theme_engine.model.build import build_model, counted_amounts
from tests import xlsx_recalc
from tests.theme_engine import r2b_fixtures as F
from tests.theme_engine.golden_model import golden_model

MADE = date(2026, 12, 24)
SLUGS = ("cement", "private-banks", "us-semiconductors", "insurance")


@lru_cache(maxsize=None)
def made(slug: str):
    """(the model, its workbook's builder, the book, the file)."""
    model = golden_model(slug)[2]
    b = W._Builder(model, MADE)
    book = b.build()
    return model, b, book, book.to_bytes()


def as_deck(v, r) -> str:
    """A cell's value as the deck's formatter prints one of its kind."""
    if isinstance(v, str):
        return v
    return fmt.show(round(v * 100, 9) if r.kind in ("pct", "chg") else v, r.kind, "ok", r.unit)


def whole(t: str) -> str:
    return t.replace(".0%", "%")          # a margin filed in whole points prints "13%" on the deck, "13.0%" in a column of percentages


@pytest.mark.parametrize("slug", SLUGS)
def test_every_figure_of_the_parts_is_the_deck_s(slug):
    model, b, book, _ = made(slug)
    bad = []
    for ref, (sheet, row, col) in b.checks.items():
        r = R.resolve(model, ref)
        v = book.get(sheet).cells[(row, col)].value
        want = fmt.show(r.value, r.kind, r.state, r.unit)
        if whole(as_deck(v, r)) != whole(want):
            bad.append((ref, want, v))
    assert bad == []
    # nothing the parts are compared by is left unchecked: the theme's and every counted part's totals and medians
    for scope in ["theme"] + [f"layer:{i}" for i in b.own]:
        assert {f"{scope}:members:count", f"{scope}:revenue:sum", f"{scope}:cap:sum", f"{scope}:pe:median", f"{scope}:roe:median"} <= set(b.checks)
    assert sum(1 for s, r_, c in b.checks.values() if book.get(s).cells[(r_, c)].formula) > 40
    # the cover's figures are links to the summary's
    cover = book.get("Cover")
    links = [c for c in cover.cells.values() if c.formula]
    assert len(links) >= 5 and all("'Summary by part'!" in c.formula for c in links)
    assert links[0].value == R.value(model, "theme:members:count")


@pytest.mark.parametrize("slug", SLUGS)
def test_every_sheet_holds_something_and_no_cell_is_an_error(slug):
    model, b, book, data = made(slug)
    names = [s.name for s in book.sheets]
    assert names[:3] == ["Cover", "Summary by part", "Companies"] and names[-1] == "Sources and method"
    assert "What changed" not in names and "Operating figures" not in names
    assert {"cement": "Balance sheets", "private-banks": "Industry measures", "us-semiconductors": "Five years",
            "insurance": "Industry measures"}[slug] in names
    lender = slug in ("private-banks", "insurance")
    assert ("Balance sheets" in names) is not lender                  # a lender's debt is its business
    words = []
    for s in book.sheets:
        vals = [c.value for c in s.cells.values() if c.value not in (None, "")]
        assert len(vals) >= 10, s.name                  # a title, what it is, its headings and a row at least
        assert not [v for v in vals if isinstance(v, X.XErr)], s.name
        words += [v for v in vals if isinstance(v, str)]
    companies = {b.company(s) for _x, s in b.syms} | {b.company(s) for x in model.layers for s in x.adjacent}
    said = " ".join(w for w in words if w not in companies)
    assert not re.search(r"\b(v1|v2|engine|stage|layer|gate|pipeline|None|nan)\b", said), re.findall(r".{20}\b(?:v1|v2|engine|stage|layer|gate|pipeline|None|nan)\b.{20}", said)
    assert "not investment advice" in said.lower()
    heads = {c.value for (r, _c), c in book.get("Companies").cells.items() if r == W.HEAD_ROW}
    assert ("EBITDA margin" in heads) is not lender and ("Return on assets (ROA)" in heads) is lender


def test_the_file_opens_with_its_formulas_names_filter_links_and_charts():
    model, b, book, data = made("cement")
    wb = openpyxl.load_workbook(io.BytesIO(data))
    ws = wb["Summary by part"]
    f = ws["G5"].value                                                    # an array formula in words: the part's rows, counted, with the figure
    assert f.ref == "G5" and 'MEDIAN(IF((Part=$A5)*(Counted="Yes")*ISNUMBER(EBITDA_margin),EBITDA_margin))' in f.text
    assert ws["C5"].value.startswith("=") and "SUMIFS(Revenue,Part,$A5,Counted,\"<>No\")" in ws["C5"].value
    n = len(b.syms)
    assert wb.defined_names["EBITDA_margin"].attr_text == f"'Companies'!$H$6:$H${5 + n}"
    co = wb["Companies"]
    assert co.freeze_panes == "B6" and co.auto_filter.ref.startswith("A5:") and co.auto_filter.ref.endswith(str(5 + n))
    assert co["F6"].number_format == W.INDIAN_FORMAT and co["H6"].number_format.startswith("0.0%")
    assert co.data_validations.dataValidation[0].formula1 == '"Yes,Segment only,No"'
    assert co.column_dimensions["A"].width >= 34 and co["A5"].font.b
    cover = wb["Cover"]
    places = [c.hyperlink.location for row in cover.iter_rows() for c in row if c.hyperlink]
    assert len(places) == len(wb.sheetnames) - 1 and all(p.split("!")[0].strip("'") in wb.sheetnames for p in places)
    z = zipfile.ZipFile(io.BytesIO(data))
    assert [len(wb[s]._charts) for s in ("Summary by part", "Five years")] == [2, 3]
    chart = z.read("xl/charts/chart1.xml").decode()
    assert "'Summary by part'!$C$5" in chart and "<c:numCache>" in chart and "<c:pt " in chart          # its points kept for a viewer that draws no formula
    # the results are stored beside the formulas, for a viewer that never calculates
    kept = openpyxl.load_workbook(io.BytesIO(data), data_only=True)["Summary by part"]
    assert kept["B5"].value == len(b.layers[0].members) and isinstance(kept["G5"].value, float)
    assert len(data) < 200_000


@pytest.mark.parametrize("slug", ("private-banks", "us-semiconductors"))
def test_libreoffice_works_every_formula_out_to_the_same_answers_where_installed(slug):
    """(Where LibreOffice is not installed, as on the CI runner, the writer's own answers are checked against the deck above.)"""
    _m, _b, book, _d = made(slug)
    if not xlsx_recalc.available():
        return
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_recalc.recalculated(book.to_bytes(cached=False))), data_only=True)
    n = 0
    for s in book.sheets:
        for (r, c), cell in s.cells.items():
            if cell.formula is None:
                continue
            got = wb[s.name].cell(r, c).value
            n += 1
            if isinstance(cell.value, (int, float)):
                assert got == pytest.approx(cell.value, rel=1e-9, abs=1e-9), (s.name, X.ref(r, c), cell.formula)
            else:
                assert (got or "") == (cell.value or ""), (s.name, X.ref(r, c), cell.formula)
    assert n > 200


def test_a_figure_left_out_of_the_medians_is_words_and_one_kept_is_a_number():
    model, b, book, _ = made("us-semiconductors")
    co = book.get("Companies")
    row_of = {s: W.FIRST + i for i, (_x, s) in enumerate(b.syms)}
    col_of = {c.value: k for (r, k), c in co.cells.items() if r == W.HEAD_ROW}
    out = kept = 0
    for _x, s in b.syms:
        for k in b.has:
            fv = R.company_figure(model, s, k)
            cell = co.cells[(row_of[s], col_of[W.HEAD_OF[k]])]
            if fv is not None and fv.usable():
                assert isinstance(cell.value, float), (s, k)
                if fv.mark:
                    kept += 1
                    assert not any(x in cell.style.fmt for x in "§◊‡†")          # (changed on purpose, Release 230: said on its own sheet, no symbol)
            else:
                out += 1
                assert cell.value == (R.display(model, f"co:{s}:{k}") if fv is not None else "–"), (s, k)
    assert out > 50 and kept > 10
    marked = book.get("Figures with care")
    rows = {(c.value, marked.cells[(r, 4)].value): r for (r, k), c in marked.cells.items() if k == 2 and r > 4}
    r = rows[("INTC", "Net margin")]
    assert marked.cells[(r, 7)].value == "Yes" and "on the year" in marked.cells[(r, 8)].value
    # a figure the deck prints as n.m. prints no number here either
    nm = [r for r in rows.values() if str(marked.cells[(r, 5)].value).startswith("n.m.")]
    assert nm and all(marked.cells[(r, 6)].value == "–" for r in nm)
    # each company's place in the theme by what it rests on (l55), and the theme's mix of them on the method sheet
    seen = {co.cells[(row_of[s], col_of["Its place in the theme rests on"])].value for _x, s in b.syms}
    assert {"Checked in its own words", "Official industry only"} <= seen
    assert any(isinstance(c.value, str) and c.value.startswith("Checked in its own words: ") for c in book.get("Sources and method").cells.values())


def test_leaving_a_company_out_moves_the_totals_and_the_medians():
    model = golden_model("cement")[2]
    b = W._Builder(model, MADE)
    book = b.build()
    x = b.layers[0]
    drop = [s for y, s in b.syms if y is x][0]
    co = book.get("Companies")
    row = next(r for (r, k), c in co.cells.items() if k == 2 and c.value == drop)
    co.cells[(row, 4)].value = "No"
    got = X.evaluate(book)
    val = lambda s, key: (lambda fv: float(fv.value) if fv is not None and fv.usable() else None)(R.company_figure(model, s, key))     # noqa: E731
    rest = [s for s in x.members if s != drop]
    assert got[("Summary by part", 5, 2)] == len(rest)
    assert got[("Summary by part", 5, 3)] == pytest.approx(sum(val(s, "revenue") or 0 for s in rest))
    assert got[("Summary by part", 5, 7)] == pytest.approx(median(v for s in rest if (v := val(s, "ebitda")) is not None) / 100, abs=6e-5)
    head = book.get("Companies").cells[(W.HEAD_ROW - 1, 4)].formula
    assert head == "SUM(Shown)" and got[("Companies", W.HEAD_ROW - 1, 4)] == len(b.syms)        # the filter's own row: every row shown


def _small(parents=None, segs=None):
    """A theme of two parts of four companies each on the synthetic theme's figures, with parents and a conglomerate as given."""
    src = next(m for _n, m in F.synthetic() if sum(1 for c in m.companies.values() if c.figures and c.figures.figures.get("revenue")
                                                   and c.figures.figures["revenue"].usable() and c.figures.figures.get("cap") and c.figures.figures["cap"].usable()) >= 8)
    syms = [s for s, c in src.companies.items() if c.figures and (f := c.figures.figures).get("revenue") and f["revenue"].usable() and f.get("cap") and f["cap"].usable()][:8]
    a, z = LayerDef(id="a", name="Steel works", order=0), LayerDef(id="b", name="Sellers", order=1)
    comps = {s: Company(symbol=s, region="IN", name=f"{s} Ltd", parent=Parent(symbol=syms[parents[i][0]], pct=parents[i][1]) if i in (parents or {}) else None,
                        segments=[Segment(name="Steel", share_pct=segs[i])] if i in (segs or {}) else []) for i, s in enumerate(syms)}
    dec = [MembershipDecision(symbol=s, role="conglomerate_segment" if i in (segs or {}) else "core", layer_id="a" if i < 4 else "b", confidence="high")
           for i, s in enumerate(syms)]
    mem = Membership(theme_id="t", region="IN", name="Steel works and sellers", layers=[a, z], decisions=dec)
    return build_model(mem, comps, {s: src.companies[s].figures for s in syms}, F.WHEN), syms


@pytest.mark.parametrize("parents,segs", [({1: (0, 60.0)}, None), ({5: (0, 60.0)}, None), (None, {2: 40.0}), ({5: (0, 51.0), 1: (0, 70.0)}, {3: 25.0})])
def test_a_subsidiary_and_a_segment_are_counted_as_the_model_counts_them(parents, segs):
    """A parent and its listed subsidiary in one part and in two; a conglomerate counted by its segment only: the file's totals are the
    model's, part by part and for the theme, and a conglomerate's margins stay out of the medians."""
    model, syms = _small(parents, segs)
    b = W._Builder(model, MADE)
    book = b.build()
    got = X.evaluate(book)
    for ref in [f"{s}:{k}" for s in ("theme", "layer:a", "layer:b") for k in ("revenue:sum", "cap:sum", "members:count", "ebitda:median")]:
        r = R.resolve(model, ref)
        v = got[b.checks[ref]]
        if r.state == "too_few" or r.value is None:
            assert v in ("few", "–"), ref
        else:
            assert v == pytest.approx(r.value / (100 if r.kind == "pct" else 1), abs=0.01 if r.kind == "amt" else 1e-9), ref
    amounts = counted_amounts(model)
    assert sum(amounts["theme"][0].values()) == pytest.approx(R.value(model, "theme:revenue:sum"))
    heads = [c.value for (r, _c), c in book.get("Companies").cells.items() if r == W.HEAD_ROW]
    assert "Revenue in the totals" in heads or "Market value in the totals" in heads
    if segs:
        rows = {book.get("Companies").cells[(r, 2)].value: c.value for (r, k), c in book.get("Companies").cells.items() if k == 4 and r >= W.FIRST}
        assert [rows[syms[i]] for i in segs] == ["Segment only"] * len(segs)


def test_a_theme_with_no_company_counted_still_opens():
    model, _ = _small()
    bare = model.model_copy(update={"layers": [x.model_copy(update={"members": [], "adjacent": list(x.members)}) for x in model.layers], "aggregates": {}, "series": {}})
    book = W.build(bare, MADE)
    assert [s.name for s in book.sheets] == ["Cover", "Listed, not counted", "Sources and method"] and book.to_bytes()[:2] == b"PK"


def test_the_points_under_review_are_said_on_the_cover_and_listed_with_the_method():
    model, _ = _small()
    book = W.build(model, MADE, {"count": 2, "items": [{"what": "A margin is being checked."}, {"what": "A name is cut short."}]})
    cover = [c.value for c in book.get("Cover").cells.values()]
    assert "2 points, listed on Sources and method" in cover
    assert "A name is cut short." in [c.value for c in book.get("Sources and method").cells.values()]


# ---------- the served version, and the route ----------
def test_the_workbook_is_made_from_the_served_dive_s_model(monkeypatch):
    model, _ = _small()
    monkeypatch.setattr(files, "model_of", lambda dive, profile, store: model if dive["engine_key"] == "k" else None)
    body = files.workbook_for("IN", "T", {}, {"engine_key": "k"}, {"plan": "basic"}, MADE, store=object())
    assert openpyxl.load_workbook(io.BytesIO(body)).sheetnames[0] == "Cover"
    assert files.workbook_for("IN", "T", {}, {"engine_key": "gone"}, None, MADE, store=object()) is None          # no model kept: not ready
    assert files.workbook_for("IN", "T", {}, {"engine_fallback": "not_ready"}, None, MADE, store=object()) is None
    monkeypatch.setattr(files, "model_of", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    assert files.workbook_for("IN", "T", {}, {"engine_key": "k"}, None, MADE, store=object()) is None


from tests.test_research_api import api  # noqa: E402,F401  (the research API on the fake sources)

URL = "/research/theme-dive/workbook?q=AI%20data%20centers&region=US"


def test_the_route_answers_as_the_deck_does_and_counts_only_a_file_sent(api, monkeypatch):      # noqa: F811
    from app import main
    from app.intel import routes, theme_routes
    from tests.engine_standin import engine_files
    monkeypatch.setattr(routes, "public_facts", lambda region, sym: None)
    engine_files(monkeypatch)
    main.app.dependency_overrides[main.current_profile] = lambda: {"id": "u1", "_plan": "basic", "plan": "basic"}
    theme_routes.DECK_CACHE.clear()
    # its first page is being made: 202, ask again; nothing counted
    real = theme_routes.page_dive

    def busy(*a, **k):
        raise theme_routes.Preparing("Preparing AI data centers: reading its companies' figures.")
    monkeypatch.setattr(theme_routes, "page_dive", busy)
    r = api.get(URL)
    assert r.status_code == 202 and r.json()["preparing"] and r.json()["retry_after"] and not [u for u in api.usage if u.startswith("deck")]
    # no version passes: 503 in plain words, as the deck; nothing counted
    monkeypatch.setattr(theme_routes, "page_dive", lambda *a, **k: {"layers": [], "engine_fallback": "not_ready", "engine_served": "none"})
    r = api.get(URL)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "deck_not_ready" and "workbook isn't ready" in r.json()["detail"]["message"]
    assert not [u for u in api.usage if u.startswith("deck")]
    # served: the model's workbook, made once and kept for the next ask of the same version
    monkeypatch.setattr(theme_routes, "page_dive", real)
    model, _ = _small()
    asked = []
    monkeypatch.setattr(files, "model_of", lambda dive, profile, store: asked.append(dive["engine_key"]) or model)
    a, b = api.get(URL), api.get(URL)
    assert a.status_code == b.status_code == 200 and a.content == b.content and asked == ["model:standin"]
    assert [u for u in api.usage if u.startswith("deck")][:2] == ["deck", "deck:theme:US:ai-data-centers"]
    assert json.dumps(openpyxl.load_workbook(io.BytesIO(a.content)).sheetnames).count("What changed") == 0
