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


def test_a_passing_build_closes_it_and_admin_is_told_once_a_day():
    assert W.checks()[0].problem is None
    W.graded("theme", "US", "gold-miner", "Gold miners", BAD)
    c, = W.checks()
    assert "Gold miners (US) refused: C5, F4" in c.problem and c.owner_only and c.remind == 1 and c.mail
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
