"""The overhaul, the engine 1 ("see it"): a new build refused by its checks or crashed is one line in the log and one entry for Admin."""
import json
from types import SimpleNamespace as NS

import pytest

from app import db, engine_watch as W


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    kept: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))

    def update(k, fn):
        got = fn(kept.get(k))
        if got is not None:
            kept[k] = got
        return got
    monkeypatch.setattr(db, "update_setting", update)
    W._said.clear()
    W._open.update(at=0.0, d=None)
    yield kept
    W._said.clear()
    W._open.update(at=0.0, d=None)


BAD = {"counts": {"P0": 2, "P1": 1}, "passed": False, "model_key": "sha256:ab",
       "findings": [{"code": "F4", "severity": "P0", "subject": "CLF", "message": "a unit is missing"},
                    {"code": "C5", "severity": "P0", "subject": "cover:tiles", "message": "a figure is not the model's"},
                    {"code": "D2", "severity": "P1", "subject": "x", "message": "y"}]}


def test_refused_is_said_once_with_kind_market_subject_and_codes(capsys):
    for _ in range(3):
        W.graded("theme", "US", "gold-miner", "Gold miners", BAD)
    lines = [x for x in capsys.readouterr().out.splitlines() if x.startswith("engine:")]
    assert len(lines) == 1
    for w in ("theme", "refused", "Gold miners", "US", "2 P0", "F4 CLF", "C5 cover:tiles"):
        assert w in lines[0], w
    assert "D2" not in lines[0]
    row, = W.rows()
    assert (row["kind"], row["region"], row["id"], row["how"], row["codes"]) == ("theme", "US", "gold-miner", "refused", ["C5", "F4"])


def test_a_crash_says_its_type_and_place(capsys):
    from app.theme_engine import hashing
    try:
        hashing.content_hash({"x": object()}) and (_ for _ in ()).throw(TypeError("no"))
    except Exception as e:
        W.crashed("company", "IN", "TCS", "Tata Consultancy Services", e, part="workbook")
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("engine:"))
    assert "company workbook crashed" in line and "TypeError" in line and ".py:" in line and "TCS" in line
    assert W.rows()[0]["place"]


def test_a_passing_build_closes_it_and_admin_lists_the_deck_once_as_not_the_owners():
    assert W.checks()[0].problem is None
    W.graded("theme", "US", "gold-miner", "Gold miners", BAD)
    c = W.checks()[0]          # (the second is the quiet list of decks with no line, never mailed)
    # (changed on purpose, Release 266: the owner can do nothing about it, so it is listed apart and never mailed; the codes stay in known-issues and the log)
    assert c.problem == "1 deck: Gold miners (US)" and c.ours and not c.mail and W.rows()[0]["codes"] == ["C5", "F4"]
    W.graded("theme", "US", "gold-miner", "Gold miners", {"counts": {"P0": 0}, "passed": True})
    assert W.checks()[0].problem is None and W.rows() == []


def test_it_never_breaks_a_build(monkeypatch):
    monkeypatch.setattr(db, "update_setting", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    W.graded("theme", "IN", "cement", "Cement", BAD)
    W.crashed("theme", "IN", "cement", "Cement", ValueError("x"))
    W.passed("theme", "IN", "cement")


def test_the_list_is_bounded(clean, monkeypatch):
    monkeypatch.setattr(W, "KEEP", 5)
    for i in range(9):
        W.graded("company", "IN", f"S{i}", f"S{i}", BAD)
    assert len(json.loads(clean[W.KEY])) == 5


def test_a_theme_build_that_crashes_or_fails_reaches_it(monkeypatch):
    """Both engines' serving code goes through engine_watch: the theme's build and the company's click build."""
    from app.company_engine import serve as CS
    from app.theme_engine import serve as TS
    seen = []
    monkeypatch.setattr(W, "crashed", lambda *a, **k: seen.append((a[0], a[1], a[2], type(a[4]).__name__)))
    monkeypatch.setattr(TS, "build", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(TS, "_best", lambda *a, **k: {"why": a[-1]})
    out = TS._dives("US", "Gold miners", {"_library": "Gold miners"}, {}, NS(), (None, None, None), None, lambda model: [True])
    assert "ZeroDivisionError" in out[0]["why"]
    CS._click_build("IN", "TCS", None, lambda *a: 1 / 0)
    assert ("theme", "US", "gold-miners", "ZeroDivisionError") in seen or ("theme", "US", "gold-miner", "ZeroDivisionError") in seen
    assert ("company", "IN", "TCS", "ZeroDivisionError") in seen


def _rows():
    return {(r["kind"], r["part"], r["how"]) for r in W.rows()}


def _fail(*a, **k):
    raise ValueError("no")


def test_the_check_after_a_build_behind_the_page_is_listed_too(monkeypatch):
    from app.theme_engine import switch
    monkeypatch.setattr(switch, "_load", lambda *a: {})
    built = NS(model_key="k1", model=None)
    monkeypatch.setattr(switch, "whole_gate", _fail)
    assert switch.after_build("US", "Gold miners", {"_library": "Gold miners"}, {}, built, NS(), base="v2", words=(None, None)) is None
    assert ("theme", switch.SHADOW_PART, "crashed") in _rows()


def test_a_cover_and_price_pages_that_fail_are_listed_and_the_deck_is_still_drawn(monkeypatch):
    from app.theme_engine import files, market
    monkeypatch.setitem(files.COVERS, "company", _fail)
    sc = files.cover_page({"kind": "company", "header": {"symbol": "TCS", "region": "IN", "name": "Tata Consultancy Services"}, "sections": []})
    assert sc is not None and ("company", "cover (the plain one is used)", "crashed") in _rows()
    model = NS(header=NS(region="IN", theme_id="cement", name="Cement"))
    assert market.priced(model, _fail) is model and ("theme", "price pages", "crashed") in _rows()


def test_a_roll_up_that_fails_is_listed(monkeypatch):
    from app.theme_engine import rollup_view
    from app.theme_engine.model import rollup
    monkeypatch.setattr(rollup_view, "_model", lambda *a: ("cement", NS(header=NS(name="Cement")), "published", "A"))
    monkeypatch.setattr(rollup, "read_sets", _fail)
    with pytest.raises(ValueError):
        rollup_view.deck("IN", "Cement", "pdf", store=NS())
    assert ("theme", rollup_view.PART, "crashed") in _rows()


def test_a_sample_deck_that_cannot_be_given_is_listed(monkeypatch):
    from fastapi import HTTPException
    from app import computed, sample_deck
    monkeypatch.setattr(computed, "entries", _fail)
    assert sample_deck.chosen() is None and ("theme", "sample deck", "crashed") in _rows()
    monkeypatch.setattr(sample_deck, "chosen", lambda *a: {"id": "x", "label": "India defence (PDF, 2026-12-29)", "region": "IN"})
    monkeypatch.setattr(computed, "get_hk", lambda *a: None)
    with pytest.raises(HTTPException):
        sample_deck.sample_deck()
    assert ("theme", "sample deck", "not made") in _rows()
    W.passed("theme", "IN", sample_deck.SAMPLE_NAME, part="sample deck")
    assert not [r for r in W.rows() if r["part"] == "sample deck"]
