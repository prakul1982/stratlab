"""ov r1 (the owner: "any deck, be it company or anything, is fully correct"): every figure and sentence of a document worked out again from the figures
printed with it (app/adds_up.py), over the golden decks, guides and company decks; and the last check leaves a line that fails out and tells Admin."""
from __future__ import annotations

import copy
import glob
import os

import pytest

from app import adds_up as A
from app import engine_door as D
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from tests.company_engine.test_gold196 import _built
from tests.theme_engine import r2b_fixtures as F

HERE = os.path.dirname(__file__)
COMPANIES = sorted(os.path.basename(p) for p in glob.glob(f"{HERE}/golden_company/*") if os.path.isdir(p))


def _company(slug: str) -> dict:
    return to_json(_built(slug).spec)


def _theme(slug: str, kind: str = "analysis") -> dict:
    m, about = F.golden(slug)
    return files.document(m, kind, about, None)


@pytest.mark.parametrize("slug", F.golden_slugs())
def test_a_theme_s_deck_and_guide_add_up(slug):
    for kind in ("analysis", "guide"):
        spec = _theme(slug, kind)
        assert [f"{x.section}/{x.block}: {x.what}" for x in A.faults(kind, spec)] == []
        assert A.unproven(kind, spec) == []


@pytest.mark.parametrize("slug", COMPANIES)
def test_a_company_s_deck_adds_up(slug):
    spec = _company(slug)
    assert [f"{x.section}/{x.block}: {x.what}" for x in A.faults("company", spec)] == []
    assert A.unproven("company", spec) == []


# ---------- each kind of mistake is found ----------
def _cell(ref, text, value, kind="amt"):
    return {"text": text, "ref": ref, "value": value, "kind": kind, "state": "ok"}


def _doc(*blocks, title=None, header=None, sid="page"):
    return {"header": header or {"symbol": "ME", "region": "IN", "name": "Me Ltd"},
            "sections": [{"id": sid, "title": "The page", "headline_spans": title or [{"text": "A title"}], "blocks": list(blocks)}]}


def _table(rows, bid="t"):
    return {"id": bid, "kind": "table", "title": "", "columns": [], "rows": [{"key": k, "cells": c} for k, c in rows]}


def _why(kind, spec):
    return [x.what for x in A.faults(kind, spec)]


def test_coins_come_to_their_whole_to_the_paisa():
    """Snail's loss page: coins of 133.53 under a total of 133.52."""
    rows = [{"cell": _cell("per100:costs@Dec 2025", "$120.40", 120.4)}, {"cell": _cell("per100:rest@Dec 2025", "$13.13", 13.13)}]
    b = lambda t: {"id": "coins", "kind": "coins_over", "meta": {"rows": rows, "total": _cell("per100:total@Dec 2025", f"${t}", t)}}          # noqa: E731
    assert _why("company", _doc(b(133.52))) == ["coins come to 133.53 and not 133.52"]
    assert _why("company", _doc(b(133.53))) == []


def test_a_margin_a_growth_and_a_median_are_worked_out_again():
    st = lambda k, y, v: _cell(f"st:{k}@Mar {y}", f"₹{v:g} cr", v)          # noqa: E731
    years = _table([("sales", {"a": st("sales", 2023, 100), "b": st("sales", 2026, 200)}), ("profit", {"b": st("profit", 2026, 20)}),
                    ("margin", {"b": _cell("rs:net_margin@Mar 2026", "12.0%", 12.0, "pct")}),
                    ("cagr", {"b": _cell("co:ME:sales_cagr_3y", "+26.0%", 26.0, "chg")})])
    assert _why("company", _doc(years)) == ["rs:net_margin@Mar 2026 prints 12.0%; net profit over sales gives 10.00"]
    debt = lambda a, b: [{"text": "Borrowings fell from "}, _cell("st:borrowings@Mar 2023", f"₹{a} cr", a, "money"), {"text": " in Mar 2023 to "},          # noqa: E731
                         _cell("st:borrowings@Mar 2026", f"₹{b} cr", b, "money"), {"text": " in Mar 2026."}]
    assert _why("company", _doc(title=debt(6886.0, 4627.0))) == [] and "from 4627 to 6886" in _why("company", _doc(title=debt(4627.0, 6886.0)))[0]
    peers = _table([(s, {"roe": _cell(f"co:{s}:roe", f"{v}%", v, "pct")}) for s, v in (("A", 10.0), ("B", 12.0), ("C", 30.0))]
                   + [("med", {"roe": _cell("co:peers:roe", "14.0%", 14.0, "pct")})])
    assert _why("company", _doc(peers)) == ["the peers' median roe prints 14.0%; the 3 printed give 12.00"]


def test_a_theme_s_total_and_a_part_s_share_are_those_of_the_companies_listed():
    """US Restaurants: "McDonald's leads with 41.4% of the part's $55.5 bn", of which it has 48.5%: a revenue filed twice stood in the base twice."""
    co = lambda s, v: (s, {"name": {"text": s, "name": s}, "revenue": _cell(f"co:{s}:revenue", f"${v} m", v)})          # noqa: E731
    app = _table([co("MCD", 50), co("QSR", 30), co("QSP", 30)], "companies")
    app["rows"].insert(0, {"key": "band:p", "band": True, "cells": {"name": {"text": "Franchisors"}}})
    notes = _table([("once:revenue:QSP:QSR", {"mark": {"text": "QSP, revenue"}})], "notes")
    share = lambda v: [{"text": "MCD", "name": "MCD"}, {"text": " leads with "}, _cell("co:MCD:share:p", f"{v}%", v, "pct"), {"text": " of "},          # noqa: E731
                       _cell("layer:p:revenue:sum", "$80 m", 80)]
    assert _why("analysis", _doc(notes, app, title=share(62.5))) == []
    assert _why("analysis", _doc(notes, app, title=share(45.5))) == ["co:MCD:share:p prints 45.5%; its sales over its part's gives 62.50"]
    assert "layer:p:revenue:sum prints $80 m; the 3 printed added up gives 110.00" in _why("analysis", _doc(app, title=share(62.5)))


def test_a_sentence_says_what_its_figures_say():
    fell = [{"text": "Sales grew "}, _cell("co:ME:sales_cagr_5y", "−4.0%", -4.0, "chg"), {"text": " a year over five years"}]
    assert _why("company", _doc(title=fell)) == ["“Sales grew −4.0% a year over five years”: “grew” of -4"]
    peers = _table([(s, {"roe": _cell(f"co:{s}:roe", f"{v}%", v, "pct")}) for s, v in (("ME", 20.0), ("A", 10.0), ("B", 12.0), ("C", 30.0))])
    rank = lambda n: [{"text": "Me", "name": "ME"}, {"text": f" earns more on its equity than {n} of its three peers, and no peer is priced lower"}]          # noqa: E731
    assert _why("company", _doc(peers, title=rank("two"))) == []
    assert "2 of 3, not one of three" in _why("company", _doc(peers, title=rank("one")))[0]


# ---------- comparisons, and the page of a theme on the web (their first dump, 31 Dec 2026: 440 comparisons and 52 pages) ----------
def _vs(measure, **by):
    return _table([(s, {"v": _cell(f"{measure}@Dec 2025~{s}", t, v, "pct")}) for s, (t, v) in by.items()], bid=measure)


def _title(*parts):
    return [{"text": x["name"], "name": x["name"]} if isinstance(x, dict) and "ref" not in x else x if isinstance(x, dict) else {"text": x} for x in parts]


PAIR = {"symbol": "A+B+C", "symbols": ["A", "B", "C"]}


def test_a_comparison_s_title_ranks_the_companies_as_their_figures_do():
    t = _vs("rs:net_margin", A=("−4.5%", -4.5), B=("−62.3%", -62.3), C=("−9.0%", -9.0))
    size = lambda s, x: _cell(f"rs:net_margin@Dec 2025#size~{s}", f"{x}%", x, "pct")          # noqa: E731
    said = lambda a, x, b, y: _title({"name": a}, " lost the least of its sales in the year to Dec 2025, a net loss of ", size(a, x), "; ", {"name": b},          # noqa: E731
                                     " the most, ", size(b, y))
    doc = lambda title: _doc(t, title=title, header=PAIR, sid="margins")          # noqa: E731
    assert _why("compare", doc(said("A", 4.5, "B", 62.3))) == []          # (a loss said as its size, its id's company behind the mark: "#size~A")
    assert A.unproven("compare", doc(said("A", 4.5, "B", 62.3))) == []
    assert "A has −4.5%, C −9.0%" in _why("compare", doc(said("C", 9.0, "B", 62.3)))[0]
    assert "B has −62.3%, C −9.0%" in _why("compare", doc(said("A", 4.5, "C", 9.0)))[0]


def test_a_comparison_s_margins_and_growth_are_worked_out_for_each_company():
    rows = [("s", {f"{s}{y}": _cell(f"st:sales@Mar {y}~{s}", f"₹{v:g} cr", v) for s, y, v in (("A", 2023, 100.0), ("A", 2026, 133.1), ("B", 2023, 50.0), ("B", 2026, 50.0))}),
            ("p", {"A": _cell("st:profit@Mar 2026~A", "₹13 cr", 13.31), "B": _cell("st:profit@Mar 2026~B", "₹5 cr", 5.0)})]
    ok = _table([*rows, ("m", {"A": _cell("rs:net_margin@Mar 2026~A", "10.0%", 10.0, "pct"), "B": _cell("rs:net_margin@Mar 2026~B", "10.0%", 10.0, "pct")}),
                 ("g", {"A": _cell("co:A:sales_cagr_3y@~A", "+10.0%", 10.0, "chg"), "B": _cell("co:B:sales_cagr_3y@~B", "0.0%", 0.0, "chg")})])
    assert _why("compare", _doc(ok, header={"symbols": ["A", "B"]})) == []
    bad = _table([*rows, ("m", {"B": _cell("rs:net_margin@Mar 2026~B", "20.0%", 20.0, "pct")}), ("g", {"A": _cell("co:A:sales_cagr_3y@~A", "+12.0%", 12.0, "chg")})])
    assert [w.split(";")[0] for w in _why("compare", _doc(bad, header={"symbols": ["A", "B"]}))] == [
        "rs:net_margin@Mar 2026~B prints 20.0%", "co:A:sales_cagr_3y@~A prints +12.0%"]


def test_face_to_face_the_largest_figures_are_counted_again():
    m = [{"key": k, "cells": {s: _cell(f"rs:{k}@Dec 2025~{s}", f"{v}%", v, "pct") for s, v in zip("ABC", vs, strict=True)}} for k, vs in
         (("roe", (3.0, 2.0, 1.0)), ("roce", (3.0, 2.0, 1.0)), ("net_margin", (1.0, 2.0, 2.0)))]          # (the last is a tie: nobody's)
    face = {"id": "face", "kind": "face_bars", "title": "", "rows": [], "meta": {"measures": m}}
    say = lambda who, n: _doc(face, title=_title({"name": who}, f" has the largest figure on {n} of these three"), header=PAIR, sid="face")          # noqa: E731
    assert _why("compare", say("A", "two")) == []
    assert len(_why("compare", say("A", "three"))) == len(_why("compare", say("B", "two"))) == 1


def test_who_grew_fastest_is_read_off_the_picture_of_growth_alone():
    """The page on the web draws the valuation as dots as well (US Biotech, Indian automotive: a true title was called untrue by another picture's scale)."""
    dots = lambda key, vs: {"id": key, "kind": "scatter", "title": "", "rows": [], "meta": {"points": [          # noqa: E731
        {"key": s, "x": v, "size": 10.0 - i, "cells": {"x": _cell(f"co:{s}:{key}", f"{v:+}%", v, "chg")}} for i, (s, v) in enumerate(vs)]}}
    title = lambda s, v: _title("Of the two largest by revenue, ", {"name": s}, " grew fastest, at ", _cell(f"co:{s}:sales_3y", f"{v:+}%", v, "chg"), " a year")          # noqa: E731
    growth, value = dots("sales_3y", [("A", 20.6), ("B", 19.9)]), dots("pe", [("B", 88.0), ("A", 41.0)])
    assert _why("web", _doc(growth, value, title=title("A", 20.6))) == []
    assert "another of them grew faster" in _why("web", _doc(growth, value, title=title("B", 19.9)))[0]


def test_the_company_said_to_lead_its_part_has_the_largest_share():
    t = _table([(s, {"v": _cell(f"co:{s}:share:p", f"{v}%", v, "pct")}) for s, v in (("A", 48.0), ("B", 30.0))])
    lead = lambda s, v: [{"text": "In "}, {"text": "The part", "layer": "p"}, {"text": ", "}, {"text": s, "name": s}, {"text": " leads with "},          # noqa: E731
                         _cell(f"co:{s}:share:p", f"{v}%", v, "pct"), {"text": " of the part's sales"}]
    assert _why("web", _doc(t, title=lead("A", 48.0))) == []
    assert "A has more" in _why("web", _doc(t, title=lead("B", 30.0)))[0]


# ---------- the last check ----------
def test_a_line_that_fails_goes_alone_and_admin_is_told(monkeypatch):
    spec = _company("tcs")
    d = A.read("company", spec)
    victim = next(c for sid, _b, path, c in d.places if sid == "findings" and path[:2] == ("meta", "items") and str(c["ref"]).startswith("rs:") or
                  sid == "findings" and path[:2] == ("meta", "items") and c["ref"].startswith("co:TCS:"))
    bad = copy.deepcopy(spec)
    for x in A.read("company", bad).places:
        if x[0] == "findings" and x[3]["ref"] == victim["ref"]:
            x[3]["value"] = x[3]["value"] + 7
    told = []
    monkeypatch.setattr(D, "tell", lambda *a, **k: told.append((a[0], a[2], [f.code for f in a[4]], a[5])))
    got = D.cleared({"company": bad}, lambda ds: D.spec_faults("company", ds["company"]))
    assert not got.left and A.faults("company", got.docs["company"]) == []
    assert len(got.docs["company"]["sections"]) == len(spec["sections"])
    assert told and told[0][:2] == ("company", "TCS") and set(told[0][2]) == {"Z9"} and told[0][3] == "company, a line left out"


def test_a_wrong_figure_in_a_table_is_on_no_page(monkeypatch):
    """The last check of a file: the text of one cell is not its value; its row goes, the page and the rest of the table stay."""
    told = []
    monkeypatch.setattr(D, "tell", lambda *a, **k: told.append(a[5]))
    b = _built("maruti")
    js = to_json(b.spec)
    sec, cell = next((s, c) for s in js["sections"] if s["id"] == "segments" for x in s["blocks"] if x.get("kind") == "table" for r in x["rows"]
                     for c in r["cells"].values() if isinstance(c, dict) and isinstance(c.get("value"), float))
    cell["text"] = "987,654"
    pages, spec, left = D.drawn("company", {"company": js}, lambda sp, gone: files.pages_of(sp, D.said(None, gone, "company")), lambda sp: [])
    assert left == [] and told == ["company, a line left out"] and sec["id"] in [s["id"] for s in spec["sections"]]
    assert not any("987,654" in files.page_text(p) for p in pages)


def test_a_picture_that_does_not_add_up_goes_with_its_page(monkeypatch):
    spec = copy.deepcopy(_theme("cement", "guide"))
    sec, b = next((s, b) for s in spec["sections"] for b in s["blocks"] if b["kind"] == "hundred_note")
    cut = b["meta"]["cuts"][0]["cell"]
    cut["value"], cut["text"] = cut["value"] + 9, f"{A.printed(cut) + 9:.1f}"
    monkeypatch.setattr(D, "tell", lambda *a, **k: None)
    got = D.cleared({"guide": spec}, lambda ds: D.spec_faults("guide", ds["guide"]))
    assert [x["id"] for x in got.left["guide"]] == [sec["id"]] and got.left["guide"][0]["why"].startswith("Z9 ")
