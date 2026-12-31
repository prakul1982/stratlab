"""The reader's own figures in a company's Excel model (app/dcf_own.py): the same address parameters and the same limits as the page, and the page's own
answer. The answers are kept in frontend/unit/fixtures/rx-dcf-own.json, which unit/rx-dcfown.test.mjs holds lib/dcf.ts to; REGEN=1 writes it again."""
import io
import json
import os
import re
from pathlib import Path

import pytest

from app import dcf_own as O
from app import engine_door
from app import xlsx_book as X
from app.company_engine import serve
from app.company_engine.docs import workbook as W
from app.company_engine.docs import workbook_dcf as D
from tests.company_engine.test_rel217_dcf_sheets import CASH, answers, models, where  # noqa: F401  (models is a fixture)

FRONT = Path(__file__).resolve().parents[3] / "frontend"
SHARED = FRONT / "unit" / "fixtures" / "rx-dcf-own.json"

ASKS = [
    {"dcf": "g1~14_g2~6.5"},
    {"dcf": "sales~250000_margin~11.5_g1~9_g2~4_rate~10.5_forever~3_netDebt~-1200"},
    {"dcffull": "g1~12_g2~7"},
    {"dcffull": "g1~-20"},
    {"dcffull": "margin~18_dep~5"},                                  # a sheet's own capital spending after year ten follows depreciation; the page's stays
    {"dcffull": "sales~250000"},
    {"dcffull": "debt~90000_cash~1000"},                             # its weight in the discount rate too
    {"dcffull": "after~exit_timing~mid"},                            # at the multiple the page opens at
    {"dcffull": "sales~250000_g1~11_g2~6_margin~17_dep~4_tax~24_capex~6_capexEnd~5_wc~3_forever~3.5_rf~7_beta~1.2_erp~5_kd~8_debt~5000_cash~7000_after~exit_multiple~13.5_timing~mid"},
]


def own(m, dcf="", dcffull=""):
    return O.build(m, O.asked(dcf, dcffull), "pro", 83.2, "2026-12-18T10:00:00+00:00")


def share(b, sheet):
    return X.Evaluator(b.book).cell(sheet, *where((b.dcf.basic if sheet == D.BASIC else b.dcf.full)["share"]))


def test_the_file_answers_what_the_page_answers(models):  # noqa: F811
    got = {}
    for slug in ("maruti", "msft", "tatapower"):
        rows = []
        for ask in ASKS:
            b = own(models[slug], **ask)
            rows.append({**ask, "share": share(b, D.BASIC if "dcf" in ask else D.FULL)})
        got[slug] = rows
    if os.environ.get("REGEN"):
        SHARED.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
    kept = json.loads(SHARED.read_text())
    assert kept.keys() == got.keys()
    for slug in got:
        for a, z in zip(got[slug], kept[slug], strict=True):
            assert {**a, "share": 0} == {**z, "share": 0} and a["share"] == pytest.approx(z["share"], rel=1e-9), (slug, a, z)


@pytest.mark.parametrize("slug", ["maruti", "msft", "tatapower", "hdfcbank"])
def test_the_first_sheet_says_the_figures_are_the_readers_and_every_other_cell_is_as_it_was(models, slug):  # noqa: F811
    m = models[slug]
    plain = W._Builder(m, "pro", 83.2, "2026-12-18T10:00:00+00:00")
    plain.build()
    dcf = "roe~16_rate~13" if slug == "hdfcbank" else "g1~14_rate~11"
    b = own(m, dcf=dcf, dcffull="" if slug == "hdfcbank" else "sales~250000_beta~1.3_debt~4000")
    first = b.book.sheets[0]
    says = first.cells[(3, 1)].value
    assert first.name == "Cover" and says.startswith("Your own figures are in this file.") and "(it opened at 12%)" in says and "not StratLab's figures" in says
    assert (3, 1) not in plain.book.sheets[0].cells and [s.name for s in b.book.sheets] == [s.name for s in plain.book.sheets]
    changed = {}
    for sh in plain.book.sheets:
        for at, c in sh.cells.items():
            z = b.book.get(sh.name).cells[at]
            if (c.value if c.formula is None else c.formula) != (z.value if z.formula is None else z.formula):
                changed.setdefault(sh.name, []).append(at)
    assert set(changed) <= {D.BASIC, D.FULL, D.WORK, "Sources"}, {k: v[:3] for k, v in changed.items()}
    basic = b.dcf.basic
    typed = [where(basic["r"]), where(basic["m" if slug == "hdfcbank" else "g1"])]
    assert set(changed[D.BASIC]) == {(3, 1), *typed, *((r, 3) for r, _c in typed), *([] if slug == "hdfcbank" else [(where(basic["g2"])[0], 3)])}
    # the finished file passes the same check every workbook does, and no cell of it is an error
    body = b.book.to_bytes()
    assert not engine_door.workbook(body, serve.workbook_holds(m))
    for sh in b.book.sheets:
        assert len(sh.merges) == len(set(sh.merges)), "a cell merged twice is a damaged file"


def test_nothing_typed_is_the_file_every_reader_gets(models):  # noqa: F811
    assert O.asked("", "") is None and O.asked("nope~3_g1~", "after~sideways") is None
    assert O.asked("held~yes", None) is None


def test_a_figure_its_box_would_not_take_is_refused_in_words(models):  # noqa: F811
    for raw in ({"dcf": "g1~61"}, {"dcf": "rate~3.9"}, {"dcf": "forever~11"}, {"dcf": "sales~0"}, {"dcf": "sales~1e13"}, {"dcf": "roe~61"}, {"dcffull": "beta~3.1"}, {"dcffull": "wc~-41"}):
        with pytest.raises(O.OwnError):
            O.asked(raw.get("dcf", ""), raw.get("dcffull", ""))
    with pytest.raises(O.OwnError, match=r"Sales growth a year, years 1 to 5 can't be 61%: it takes -20% to 60%\."):
        O.asked("g1~61", "")
    with pytest.raises(O.OwnError, match="EV/EBITDA at year ten"):
        own(models["maruti"], dcffull="multiple~61")
    assert O.read("g1~nan_g2~inf_rate~12") == {"rate": 12.0}


def test_the_limits_are_the_pages():
    ts = (FRONT / "src" / "lib" / "dcf.ts").read_text()
    table = re.search(r"export const LIMITS = (\{.*?\n\}) as const;", ts, re.S).group(1)
    page = {}
    for kind, body in re.findall(r"^  (\w+): \{(.*?)\},$", table, re.M | re.S):
        page[kind] = {k: (float(a), float(z)) for k, a, z in re.findall(r"(\w+): \[(-?[\d.e]+), (-?[\d.e]+)\]", body)}
    assert page == {k: {n: (float(x[1][0]), float(x[1][1])) for n, x in v.items()} for k, v in O.LIMITS.items()}


def test_the_workbook_address_takes_the_pages_parameters(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main
    seen = []
    monkeypatch.setattr(main, "deck_refusal", lambda *a: None)
    monkeypatch.setattr(main, "check_deep", lambda *a: None)
    monkeypatch.setattr(main, "_long_held", lambda *a: True)
    monkeypatch.setattr(main.deck_pass, "downloaded", lambda *a: None)
    monkeypatch.setattr(main.refunds, "downloaded", lambda *a: None)
    monkeypatch.setattr(main.company_serve, "v2_workbook", lambda *a, **k: seen.append(("plain", None)) or engine_door.checked(b"PK plain"))
    monkeypatch.setattr(O, "workbook", lambda r, s, n, got, **k: seen.append(("own", got)) or engine_door.checked(b"PK own"))
    main.app.dependency_overrides[main.current_profile] = lambda: {"id": "u1", "plan": "pro", "_plan": "pro"}
    try:
        c = TestClient(main.app)
        assert c.get("/research/deep/MARUTI/workbook").content.startswith(b"PK plain")
        assert c.get("/research/deep/MARUTI/workbook?dcf=g1~14&dcffull=beta~1.2").content.startswith(b"PK own")
        assert seen == [("plain", None), ("own", {"dcf": {"g1": 14.0}, "full": {"beta": 1.2}})]
        r = c.get("/research/deep/MARUTI/workbook?dcf=g1~99")
        assert r.status_code == 400 and "it takes -20% to 60%" in r.text and len(seen) == 2
    finally:
        main.app.dependency_overrides.clear()
