"""ov round 32: four points of an old issue, each held by a rule: the day of the prices behind a multiple, who is in a median and why the others are not, labels
printed whole, and a median that moved from one making of a theme to the next."""
import functools
import json
import re
from datetime import date

import pytest

from app import db, engine_watch as W
from app.theme_engine import files, median_watch as MW
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web, workbook as WB
from app.theme_engine.figures import marks
from app.theme_engine.gates import layout as GL
from app.theme_engine.layout import checks, measure as ms
from app.theme_engine.store import MemoryBackend, Store

SLUGS = ["cement", "us-software"]


@functools.lru_cache(maxsize=2)
def _golden(slug):
    from tests.theme_engine import r2b_fixtures as F
    return F.golden(slug)


@functools.lru_cache(maxsize=2)
def _docs(slug):
    model, about = _golden(slug)
    return {k: to_json(v) for k, v in web.all_three(model, about).items()}


# ---------- 1. the day of the prices ----------
@pytest.mark.parametrize("slug", SLUGS)
def test_every_page_with_a_median_multiple_says_the_day_of_its_prices(slug):
    for kind in ("analysis", "guide"):
        d = _docs(slug)[kind]
        px = d["header"]["prices_as_of"]["text"]
        pages = [files.page_text(p) for p in files.pages_of(d)]
        said = [t for t in pages if re.search(r"P/E|P/B|EV/EBITDA", t) and re.search(r"\bmedian\b", t, re.I)]
        assert px and said and "Median P/E" in pages[0]
        assert not [t[:80] for t in said if px not in t], kind


def test_a_cover_with_no_prices_says_no_day_and_a_companys_says_its_own():
    d = {"kind": "company", "header": {"name": "Acme", "region": "IN", "symbol": "ACME", "built_at": {"text": "28 Dec 2026"}}, "sections": []}
    assert files.cover_facts(d)["foot"] == "Prepared 28 Dec 2026 with StratLab. Reported figures and the company's own words. Not investment advice."
    d["header"]["prices_as_of"] = {"text": "26 Dec 2026"}
    assert "with StratLab. Prices at the close of 26 Dec 2026. Reported" in files.cover_facts(d)["foot"]


# ---------- 2. who is in a median, and why the others are not ----------
@pytest.mark.parametrize("slug", SLUGS)
def test_the_workbook_gives_each_company_in_a_median_its_figure_and_each_one_left_out_its_reason(slug):
    m, _about = _golden(slug)
    b = WB._Builder(m, date(2026, 12, 30))
    book = b.build()
    co, reasons = b.co, {a for a, _why in marks.STATES}
    head = {co.cells[(WB.HEAD_ROW, c)].value: c for c in range(1, 60) if (WB.HEAD_ROW, c) in co.cells}
    row = {co.cells[(WB.FIRST + i, 2)].value: WB.FIRST + i for i in range(len(b.syms))}
    care = next((s for s in book.sheets if s.name == "Figures with care"), None)
    why = {(c.value, care.cells[(r, 4)].value): care.cells[(r, 8)].value for (r, k), c in care.cells.items() if k == 2 and r > 4} if care else {}
    seen = 0
    for a in m.aggregates.values():
        if a.method != "median" or a.value is None or a.metric not in b.has or not (a.scope == "theme" or a.scope.startswith("layer:")):
            continue
        name = WB.HEAD_OF[a.metric]
        assert set(a.members).isdisjoint(x.symbol for x in a.excluded) and len(a.members) == a.n
        assert all(isinstance(co.cells[(row[s], head[name])].value, (int, float)) for s in a.members), a.id
        for x in a.excluded:
            v = co.cells[(row[x.symbol], head[name])].value
            assert x.why and isinstance(v, str), (a.id, x.symbol)
            assert v in reasons or why.get((x.symbol, name)), (a.id, x.symbol, v)        # a word the file explains, or the check's own reason on its sheet
            seen += 1
    assert seen
    told = " ".join(str(c.value) for c in next(s for s in book.sheets if s.name == "Sources and method").cells.values() if c.value)
    # every mark the file prints is explained, as a cell's own value or what its formula can come to, and none that is on no sheet (ov266)
    cells = [c for s in book.sheets for c in s.cells.values()]
    stands = {a for a, _w in marks.STATES if any(c.value == a or (c.formula and f'"{a}"' in c.formula) for c in cells)}
    assert len(stands) >= 2 and {a for a, w in marks.STATES if w[1:].rstrip(".") in told} == stands


# ---------- 3. labels are whole ----------
def test_a_long_label_is_wrapped_at_its_words_never_cut():
    label = "Engineering, procurement and construction contractors for transmission lines, substations and electrification of railways"
    lines = ms.wrap(label, 12, 2.4)
    assert " ".join(lines) == label and not ms.cut_words(label, 12, 2.4)


@pytest.mark.parametrize("slug", SLUGS)
def test_no_table_of_a_deck_cuts_a_label(slug):
    for kind in ("analysis", "guide"):
        pages, _pg, _r, _a = GL.laid_out(_docs(slug)[kind])
        got = [f for f in checks.check(pages) if f.code == "L1" or "two pieces" in f.message]
        assert not got, [f.message for f in got][:3]


# ---------- 4. a median that moved ----------
@pytest.fixture
def kept(monkeypatch):
    d: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: d.get(k))

    def update(k, fn):
        d[k] = fn(d.get(k))
        return d[k]
    monkeypatch.setattr(db, "update_setting", update)
    return d


def _with(model, **new):
    """The model with some medians given another value or other companies: {id: (value, members)}."""
    aggs = dict(model.aggregates)
    for i, (v, members) in new.items():
        aggs[i] = aggs[i].model_copy(update={"value": v, "members": members})
    return model.model_copy(update={"aggregates": aggs})


def test_a_median_over_five_per_cent_from_the_last_making_is_listed_with_what_changed(kept, capsys):
    model, _ = _golden("cement")
    st = Store(MemoryBackend())
    a, b, c = (model.aggregates[f"theme:{k}:median"] for k in ("pe", "roce", "ebitda"))
    assert MW.note(st, "IN", "cement", "Cement", model, "m1") == [] and W.moves() == []
    now = st.medians("IN", "cement")
    assert now["prices"] == model.header.prices_as_of and now["m"][a.id] == [a.value, a.members]
    second = _with(model, **{a.id: (a.value * 1.2, a.members), b.id: (b.value * 1.5, b.members[1:]), c.id: (c.value * 1.04, c.members)})
    got = MW.note(st, "IN", "cement", "Cement", second, "m2")
    assert [(x["id"], x["why"]) for x in got] == [(a.id, "the same companies and the same prices: their figures changed"), (b.id, "the companies in it changed")]
    assert got[1]["left"] == b.members[:1] and got[0]["part"] == "The whole theme"
    row, = W.moves()
    assert row["n"] == 2 and row["rows"][0]["was"] != row["rows"][0]["now"]
    check = next(x for x in W.checks() if x.id == "engine-medians")
    assert check.mail is False and "Cement (IN), The whole theme, P/E" in check.problem and "ROCE" not in check.problem
    assert "medians moved" in capsys.readouterr().out
    assert MW.note(st, "IN", "cement", "Cement", second, "m2") == []                  # the same build looked at again
    third = second.model_copy(update={"header": second.header.model_copy(update={"prices_as_of": "2030-01-02"})})
    third = _with(third, **{a.id: (a.value * 1.5, a.members)})
    assert MW.note(st, "IN", "cement", "Cement", third, "m3")[0]["why"] == "the prices are of another day"
    assert next(x for x in W.checks() if x.id == "engine-medians").problem is None


def test_a_small_change_of_a_percentage_is_no_move_and_nothing_breaks_a_build(kept):
    model, _ = _golden("cement")
    i = "theme:roce:median"
    was, now = MW.of(_with(model, **{i: (0.4, ["A"])})), MW.of(_with(model, **{i: (0.6, ["A"])}))
    assert not [x for x in MW.moved(was, now, model) if x["id"] == i]
    assert MW.note(None, "IN", "cement", "Cement", model, "m1") == []


def test_the_theme_that_is_served_is_the_one_compared(kept, monkeypatch):
    """serve._best notes the medians of a build that passes, never of one that is refused."""
    import inspect
    from app.theme_engine import serve
    src = inspect.getsource(serve._best)
    assert src.index("best.p0(new)") < src.index("median_watch.note(") < src.index("best.good_candidate(")
    assert json.dumps(W.moves()) == "[]"


# ---------- 5. half-years ----------
def test_a_half_year_is_told_from_a_quarter():
    from app import half_years as H
    yrs = [("Mar 2025", 100.0), ("Mar 2026", 110.0)]
    q = lambda *x: H.months([(a, b) for a, b in x], yrs)          # noqa: E731
    halves = q(("Sep 2024", 45.0), ("Mar 2025", 55.0), ("Sep 2025", 50.0), ("Mar 2026", 60.0), ("Sep 2026", 70.0))
    assert set(halves.values()) == {6} and H.newest(halves) == 6
    assert set(q(("Sep 2025", 50.0), ("Sep 2026", 70.0)).values()) == {6}                       # two halves a year apart, as Naturewings Holidays' page has
    assert set(q(("Jun 2025", 24.0), ("Jun 2026", 30.0)).values()) == {3}                       # no half-year ends in June
    assert set(q(("Dec 2025", 24.0), ("Mar 2026", 26.0), ("Sep 2026", 27.0)).values()) == {3}
    moved = q(("Sep 2024", 45.0), ("Mar 2025", 55.0), ("Jun 2025", 26.0), ("Sep 2025", 27.0), ("Dec 2025", 28.0), ("Mar 2026", 29.0))
    assert moved == {"Sep 2024": 6, "Mar 2025": 6, "Jun 2025": 3, "Sep 2025": 3, "Dec 2025": 3, "Mar 2026": 3}
    assert H.mixed("Sep 2025", moved) and not H.mixed("Jun 2025", moved)
    # Systematic Industries: the March half printed again as "Jun 2026", sales and all
    twice = H.months([("Sep 2024", 165.0), ("Mar 2025", 282.0), ("Jun 2025", 282.0), ("Sep 2025", 254.0), ("Mar 2026", 299.0), ("Jun 2026", 299.0)],
                     [("Mar 2025", 447.0), ("Mar 2026", 553.0)])
    assert twice == {"Sep 2024": 6, "Mar 2025": 6, "Jun 2025": 0, "Sep 2025": 6, "Mar 2026": 6, "Jun 2026": 0} and H.newest(twice) == 6
    # a company whose sales stood still for one quarter files quarters
    assert set(q(("Sep 2025", 26.0), ("Dec 2025", 26.0), ("Mar 2026", 29.0), ("Jun 2026", 29.0), ("Sep 2026", 30.0)).values()) == {3}
    assert set(H.months([("Sep 2025", 50.0), ("Mar 2026", 60.0)], yrs, "US").values()) == {3}
    assert H.months([], []) == {} and H.newest({}) == 3
    assert (H.the(6, "Sep 2026"), H.the(3, "Sep 2026")) == ("the half-year to Sep 2026", "the Sep 2026 quarter")
    assert H.the(6, "Mar 2026", "Sep 2026") == "the half-years to Mar 2026 and Sep 2026" and H.the(3, "A", "B") == "the A and B quarters"


def _halves_page():
    from tests.company_engine import cdeck1a_fixtures as F
    page = F.screener_page()
    sales = dict(zip(page["pl"]["cols"], page["pl"]["rows"]["Sales +"]))
    cols = [f"{m} {y}" for y in (2023, 2024, 2025, 2026) for m in ("Mar", "Sep")][1:]
    val = [round(sales.get(c, sales.get("Mar " + str(int(c[-4:]) + 1), sales["Mar 2026"] * 1.1)) * (0.55 if c.startswith("Mar") else 0.45), 2) for c in cols]
    page["quarters"] = F.table(cols, {"Sales +": val, "OPM %": [20.0] * len(cols), "Net Profit +": [round(v / 10, 2) for v in val]})
    return page


def test_a_company_that_files_by_halves_is_said_so_on_its_deck_and_in_its_workbook():
    from app.company_engine.docs import deck
    from app.company_engine.docs import workbook as CWB
    from app.company_engine.model import build as B
    from tests.company_engine import cdeck1a_fixtures as F
    page = _halves_page()
    m = B.build(F.capture(page=page, long_piece=None))
    m = getattr(m, "model", m)
    assert m.quarterly.months == 6 and [q.label for q in m.quarterly.quarters][-1] == "Sep 2026" and not m.quarterly.seasonality.shares
    spec = deck.build(m)
    text = json.dumps(to_json(spec), ensure_ascii=False)
    sec = next(s for s in spec.sections if s.id == "quarters")
    assert sec.title == "The half-years" and "Sales in the half-year to Sep 2026 were" in sec.headline
    assert "Sep 2026 quarter" not in text and "files its results by half-years, not by quarters" in text
    names = [x.name for x in CWB.build(m).sheets]
    assert "Half-years" in names and "Quarters" not in names
    # the same page with four quarters a year is as it was
    q = B.build(F.capture())
    assert getattr(q, "model", q).quarterly.months == 3


def test_a_theme_adds_no_half_year_to_its_quarters():
    from app.theme_engine.figures.quarters import quarters_of
    halves = {"quarters": [{"quarter": "Sep 2025", "sales": 50.0, "sales_yoy": 11.0}, {"quarter": "Mar 2026", "sales": 60.0}, {"quarter": "Sep 2026", "sales": 70.0, "sales_yoy": 40.0}],
              "years": [{"year": "Mar 2026", "sales": 110.0}]}
    assert quarters_of(halves) == []
    assert len(quarters_of(halves, region="US")) == 3
    moved = {"quarters": [{"quarter": x, "sales": v, "sales_yoy": y} for x, v, y in (("Sep 2024", 45.0, None), ("Mar 2025", 55.0, None), ("Jun 2025", 26.0, None), ("Sep 2025", 27.0, -40.0))],
             "years": [{"year": "Mar 2025", "sales": 100.0}]}
    got = quarters_of(moved)
    assert [q.label for q in got] == ["Jun 2025", "Sep 2025"] and got[-1].sales_yoy is None          # a quarter against six months


# ---------- 6. companies side by side ----------
def test_three_year_ends_stand_beside_the_years_that_end_nearest():
    """Adobe (Nov), Salesforce (Jan) and Intuit (Jul): the last two were paired and all three met only in 2024."""
    from app.company_engine.compare import doc as D
    pts = [(date(y, m, 28), s, f"{lab} {y}") for s, m, lab, ys in (("ADBE", 11, "Nov", (2023, 2024, 2025)), ("CRM", 1, "Jan", (2024, 2025, 2026)), ("INTU", 7, "Jul", (2023, 2024, 2025, 2026)))
           for y in ys]
    cols = D.columns(pts, 6, years=True, cut=D.year_cut(pts))
    assert [c["label"] for c in cols] == ["Jul 2023 / Nov 2023 / Jan 2024", "Jul 2024 / Nov 2024 / Jan 2025", "Jul 2025 / Nov 2025 / Jan 2026", "Jul 2026"]
    assert [c["axis"] for c in cols][-2:] == ["Jul 2025 to Jan 2026", "Jul 2026"] and D.axis_note(cols) and not D.axis_note(cols[-1:])
    # two year-ends half a year apart: from the newest back, as before; one year-end: nothing to cut
    two = [(date(2026, 6, 30), "MSFT", "Jun 2026"), (date(2025, 6, 30), "MSFT", "Jun 2025"), (date(2025, 12, 31), "GOOGL", "Dec 2025"), (date(2024, 12, 31), "GOOGL", "Dec 2024")]
    assert [c["label"] for c in D.columns(two, 6, years=True, cut=D.year_cut(two))] == ["Dec 2024 / Jun 2025", "Dec 2025 / Jun 2026"]
    assert D.year_cut(two[:2]) is None
    # a company that moved its year-end has two years in one: by nearness, none of them lost
    moved = [*two, (date(2025, 9, 30), "GOOGL", "Sep 2025")]
    assert sum(len(c["of"]) for c in D.columns(moved, 6, years=True, cut=D.year_cut(moved))) == 5


def test_words_in_a_cell_of_the_glance_table_wrap():
    """A comparison's "Not filed for Jan 2026 / Jul 2026" was held to one line, and the whole document refused for running over its cell."""
    from app.theme_engine.viz import multiples as M
    cols = [{"id": k, "label": k.upper()} for k in "abcdefg"]
    said = "Not filed for Jan 2026 / Jul 2026"
    row = lambda n, first: {"name": n, "cells": {k: {"value": 5.0 + i, "display": f"{5 + i}.0%"} if i or first is None else {"value": None, "display": first}          # noqa: E731
                                                  for i, k in enumerate("abcdefg")}}
    for w in (6.0, 10.0):
        sc = M.scorecard([row("Adobe", said), row("Salesforce", None)], cols, w=w, h=3.0, vid="x")
        it = [x for x in sc.items if "Not" in " ".join(getattr(x, "lines", []) or []) and " ".join(x.lines) == said]
        assert len(it) == 1 and len(it[0].lines) > 1 and it[0].role != "number"
        assert not sc.overflow and not checks.check_scene(sc, "x")


# ---------- 7. another's words end on a word that ends something ----------
@pytest.mark.parametrize("was,now", [
    ("Notice of the meeting of the equity shareholders to be held at", "Notice of the meeting of the equity shareholders to be held"),
    ("'Change in the Corporate Office Address of Registrar & Share Transfer Agent (RTA) of the Company i.e", "Change in the Corporate Office Address of Registrar & Share Transfer Agent (RTA) of the Company"),
    ("Intimation of Record Date for the purpose of the demerger under (Listing Obligations and…", "Intimation of Record Date for the purpose of the demerger"),
    ("Composite Scheme of Arrangement between Vedanta Limited and", "Composite Scheme of Arrangement between Vedanta Limited"),
    ("Appointment of a Director (DIN 0123", "Appointment of a Director"),
    ("'A' category plant opens in Jharsuguda", "'A' category plant opens in Jharsuguda"), ("Approval under", "Approval under"),
    ("S&P upgraded its rating", "S&P upgraded its rating"), ("The unit was turned on.", "The unit was turned on.")])
def test_a_filings_title_never_ends_on_a_joining_word_or_an_open_bracket(was, now):
    """Vedanta's web page left "What most investors miss" out (31 Dec): a line of it ended on "at"."""
    from app.company_engine.docs.sections.base import quoted
    from app.company_engine.flags import wording as FW
    from app.theme_engine.narrative import text as T
    assert quoted(was)["text"] == now
    got = FW.spans("approvals.filed", {"date": "2026-12-01", "title": was}, lambda slot: {"text": "1 Dec 2026", "ref": slot})
    assert "".join(x["text"] for x in got) == f"Filed on 1 Dec 2026: {now}." or was.endswith(".")
    assert not T.placeholder(now)
    assert quoted("That is the plant we turned on", "company")["text"] == "That is the plant we turned on"          # a speaker's words are theirs


def test_a_missing_space_after_an_and_sign_is_put_back():
    from app.theme_engine.narrative.blurbs import tidy
    assert tidy("The company is in IT Sales &Services.") == "The company is in IT Sales & Services."
    assert tidy("GVT&D and AT&T and P &L.") == "GVT&D and AT&T and P &L."


# ---------- point 2 of the four: every company a median leaves out is named with a reason ----------
def test_a_figure_only_the_industrys_median_leaves_out_is_listed_with_care():
    from datetime import date
    from app.theme_engine.docs import workbook as W
    from tests.theme_engine.r2b_fixtures import golden
    m = golden("nbfcs")[0]
    sh = W._Builder(m, date(2026, 12, 30)).build().get("Figures with care")
    rows = {(sh.cells[(r, 2)].value, sh.cells[(r, 4)].value): sh.cells[(r, 8)].value for (r, c) in sh.cells if c == 2 and r > 4}
    out = [(e.symbol, a.metric) for a in m.aggregates.values() if a.scope.startswith("family:") and a.method == "median" and a.metric in ("gnpa", "nii_assets")
           for e in a.excluded if "F7: outside" in e.why]
    assert out and all((s, W.HEAD_OF[k]) in rows for s, k in out)
    assert "industry's median" in rows[("SBICARD", "Net interest income / assets")]


# ---------- point 1 of the four: a company with no close of its own, beside its peers' multiples ----------
def test_a_company_with_no_close_says_the_day_of_its_peers_multiples():
    from app.company_engine import serve
    from app.company_engine.docs import deck
    from app.company_engine.model import build as MB
    from tests.company_engine import test_cfix193_peers as T
    inp = T.FX.golden("gensoleng")
    c = T.FX.companies()["gensoleng"]
    m = serve.build(c["region"], c["symbol"], built_at=T.BUILT_AT, inputs=inp, readers=MB.Readers(peer_facts=T._peer_reader(inp))).model
    own = GL.source_line(deck.build(m))
    assert "exchange closes of " in own
    bare = m.model_copy(update={"header": m.header.model_copy(update={"prices_as_of": None}),
                                "peers": m.peers.model_copy(update={"members": [p.model_copy(update={"price_at": "2026-12-22"}) for p in m.peers.members]})})
    assert "exchange closes of 22 Dec 2026" in GL.source_line(deck.build(bare))
    none = bare.model_copy(update={"peers": m.peers.model_copy(update={"members": [p.model_copy(update={"price_at": None}) for p in m.peers.members]})})
    assert "exchange closes of" not in GL.source_line(deck.build(none))
