"""tax165: the advance-tax landing's quick estimate with a salary (POST /public/tax-tryout/typed, tax_tryout.typed `other`).

The one-box estimate assumed no other income, so ₹2,00,000 of short-term gains came out as ₹0 (the basic exemption and the 87A rebate take it),
which is wrong for a visitor with a salary. With `other` the year is worked out on the salary too, the tax on the salary alone is taken as
already cut as TDS, and the instalments are what the gains add. With no salary typed the answer is as before."""
import pytest

from app import tax_tryout
from tests.test_tax122_tryout import TODAY, settings_snapshot, w  # noqa: F401  (the fixture)


def typed(c, body, ip="203.0.113.65"):
    return c.post("/public/tax-tryout/typed", json=body, headers={"X-Forwarded-For": ip})


def test_short_term_gains_alone_are_still_no_advance_tax(w):
    d = typed(w["client"], {"stcg": 200000}).json()
    a = d["advance"]
    assert a["tax"] == 0 and a["net"] == 0 and a["due"] is False
    assert d["other"] == 0 and d["salary_tax"] == 0
    assert d["notes"][0] == tax_tryout.TYPED_NOTE                      # the no-other-income words, unchanged
    # the same as the call without the new field at all (the route's default), and as the function's own default
    assert typed(w["client"], {"stcg": 200000, "other": 0}).json()["advance"] == a
    assert tax_tryout.typed(200000, 0, 0, 0, today=TODAY)["advance"] == a


def test_with_a_salary_the_instalments_are_what_the_gains_add(w):
    d = typed(w["client"], {"stcg": 200000, "other": 1500000}).json()
    a = d["advance"]
    # the engine's own figure: the year with the salary and the gains, less the year with the salary alone
    salary_only = tax_tryout.work_out([], [], {}, TODAY, 0.0, {TODAY.year: {"other": 1500000, "salary": 1500000}})["advance"]["tax"]
    assert d["salary_tax"] == pytest.approx(salary_only, abs=0.01) and salary_only > 0
    assert a["tax"] == pytest.approx(salary_only + a["net"], abs=0.01)
    # 20% on the short-term gain (above the basic exemption, no 87A rebate at this income), plus 4% cess
    assert a["net"] == pytest.approx(200000 * 0.20 * 1.04, abs=10) and a["net"] > 40000
    assert a["due"] is True
    assert a["by_mar"]["required"] == pytest.approx(a["net"], abs=0.01)
    assert a["by_dec"]["required"] == pytest.approx(round(0.75 * a["net"], 2), abs=0.02)
    assert d["other"] == 1500000 and d["tds"] == 0
    assert d["notes"][0] == tax_tryout.TYPED_NOTE_OTHER and "already cut as TDS by your employer" in d["notes"][0]
    assert "not tax advice" in d["notes"][1]


def test_typed_tds_still_comes_off_on_top_of_the_salary(w):
    base = typed(w["client"], {"stcg": 200000, "other": 1500000}).json()["advance"]
    a = typed(w["client"], {"stcg": 200000, "other": 1500000, "tds": 10000}).json()["advance"]
    assert a["by_mar"]["required"] == pytest.approx(base["net"] - 10000, abs=0.01)


def test_fno_income_with_a_salary_is_taxed_at_the_slab_above_it(w):
    d = typed(w["client"], {"business": 300000, "other": 1500000}).json()
    a = d["advance"]
    assert a["net"] > 0 and a["due"] is True and a["by_dec"]["required"] > 0
    assert typed(w["client"], {"business": 300000}).json()["advance"]["net"] < a["net"]      # more than with no salary


def test_a_negative_or_silly_salary_is_refused(w):
    for body in ({"stcg": 200000, "other": -1}, {"stcg": 200000, "other": 1e12}, {"stcg": 200000, "other": "lots"}):
        r = typed(w["client"], body)
        assert r.status_code in (400, 422), (body, r.text)
    assert typed(w["client"], {"stcg": 200000, "other": -1}).status_code == 400


def test_nothing_is_stored(w):
    before = settings_snapshot(w)
    assert typed(w["client"], {"stcg": 200000, "other": 1500000}).status_code == 200
    assert settings_snapshot(w) == before
