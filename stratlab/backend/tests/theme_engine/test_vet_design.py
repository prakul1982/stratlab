"""vet lane (13 Dec 2026): what the v2 engine got wrong on live data in shadow mode, each fixed globally and checked here.

- IT services: the parts' table beside its chart left the names no room ("IT infrastructure, cloud and systems integration" on 7 lines, the
  measure columns off the page): a table whose measures leave its names no room for two lines is split by its columns;
- Private banks: "Median CASA ratio 31.6% and net interest margin 3.3%" from 7 of 29 banks (D8): a lens measure in a title says whose it is;
  the deck's lens table no longer repeats the tiles' measures (the whole table went to the appendix and left the tiles alone on a page 49%
  full, D1);
- the golden harness answers the engine's business-update reader from the capture, as production does."""
from __future__ import annotations

import functools

from app.theme_engine.layout import measure as ms
from app.theme_engine.layout.table import TableSpec, _measure_one, measure_table, table_scene

NAMES = ["Large-scale outsourcing and managed services", "IT infrastructure, cloud and systems integration",
         "Healthcare and digital business process services", "Data centres, hosting and networks", "Makers of their own products"]
HEAD = ["Part", "EBITDA margin", "Together", "Net margin", "ROCE", "ROE", "Revenue growth", "Debt to equity", "P/E", "P/B"]


def _wide() -> TableSpec:
    return TableSpec(HEAD, [[n, "18.3%", "22.8%", "12.3%", "23.0%", "17.5%", "+12.4%", "0.12x", "25.1x", "4.2x"] for n in NAMES],
                     [False] + [True] * 9)


def _name_lines(sc) -> list[int]:
    return [len(it.lines) for it, _x, _y, _s in sc.walk() if getattr(it, "role", "") == "name"]


# ---------- 1. a table's names never past two lines ----------
def test_a_table_too_wide_for_its_names_is_split_by_its_columns():
    t = _wide()
    assert any(p.startswith("name '") for p in _measure_one(t, 5.97).problems)       # the live failure: half a page, nine measures
    lay = measure_table(t, 5.97)
    assert len(lay.groups) == 2 and not lay.problems
    for cols, _sub in lay.groups:
        assert cols[0] == 0                                    # every group carries the part's name
    assert sorted(c for cols, _s in lay.groups for c in cols if c) == list(range(1, 10))     # every measure once
    sc = table_scene(t, 5.97, "economics_table")
    assert not sc.overflow and max(_name_lines(sc)) <= 2
    assert abs(sc.h - lay.height) < 1e-6
    assert abs(measure_table(t.part(0, 2), 5.97).height - lay.height_of(0, 2)) < 1e-6
    # a column's cells keep the column's precision group across the split (L7)
    groups = {getattr(it, "group", "") for it, *_ in sc.walk() if getattr(it, "role", "") == "number"}
    assert {f"economics_table:col{c}" for c in range(1, 10)} <= groups


def test_a_table_whose_names_fit_is_measured_as_before():
    t = TableSpec(HEAD[:4], [[n, "18.3%", "22.8%", "12.3%"] for n in NAMES], [False, True, True, True])
    lay = measure_table(t, 12.13)
    assert not lay.groups and lay.widths == _measure_one(t, 12.13).widths


def test_no_golden_table_names_past_two_lines():
    from tests.theme_engine import r2c_golden_run as R
    for slug in ("it-services", "us-software"):
        r = R.report(slug)
        assert not [f for f in r.findings if f.code == "L1" and "lines where 2 fit" in f.message], slug


# ---------- 2. a lens title says whose its figures are ----------
@functools.lru_cache(maxsize=None)
def _banks():
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden("private-banks")
    return model, {k: to_json(v) for k, v in web.all_three(model, about).items()}


def _text(spans) -> str:
    return "".join(str(x.get("text") or "") for x in spans or [] if isinstance(x, dict))


def test_the_golden_harness_reads_business_updates_as_production_does():
    from tools import golden as G
    src = G.GoldenSource(G.inputs("private-banks"))
    row = src.business("KOTAKBANK")
    assert row and row.get("measures") and any("CASA" in m["metric"] for m in row["measures"])
    model, _ = _banks()
    casa = model.aggregates["family:banks:casa:median"]
    assert 3 <= casa.n < casa.of * 2 / 3                    # CASA from business updates, for a few banks only


def test_a_lens_title_on_a_thin_measure_says_whose_it_is():
    from app.theme_engine.gates import design as D
    model, docs = _banks()
    for kind, sid in (("analysis", "sector_lens"), ("guide", "numbers"), ("web", "sector_lens")):
        sec = next(s for s in docs[kind]["sections"] if s["id"] == sid)
        text = sec["headline"]
        assert "CASA" in text and "banks that disclose it" in text, (kind, text)
        assert _text(sec["headline_spans"]) == text and not D.scope_findings(model, sid, sec["headline_spans"])


def test_a_lens_measure_of_fewer_than_three_companies_never_leads_a_title():
    model, docs = _banks()
    assert model.aggregates["family:banks:nim:median"].n < 3
    sec = next(s for s in docs["analysis"]["sections"] if s["id"] == "sector_lens")
    assert "net interest margin" not in sec["headline"].lower()


def test_the_decks_lens_table_does_not_repeat_its_tiles():
    _model, docs = _banks()
    sec = next(s for s in docs["analysis"]["sections"] if s["id"] == "sector_lens")
    tiles = next(b for b in sec["blocks"] if b["id"] == "lens_tiles")
    table = next(b for b in sec["blocks"] if b["id"] == "lens_kpis")
    shown = {t.get("key") for t in tiles["meta"]["tiles"]}
    assert shown and not shown & {r.get("key") for r in table["rows"]}
