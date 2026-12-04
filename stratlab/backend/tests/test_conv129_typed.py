"""conv129: the advance-tax landing's no-file route (POST /public/tax-tryout/typed, tax_tryout.typed): amounts typed in, worked out with the
same code as a file, nothing stored, held to the sample's per-address limit."""
from datetime import date

import pytest

from app import tax_tryout
from tests.test_tax122_tryout import TODAY, settings_snapshot, w  # noqa: F401  (the fixture)


def typed(c, body, ip="203.0.113.9"):
    return c.post("/public/tax-tryout/typed", json=body, headers={"X-Forwarded-For": ip})


def test_typed_gains_give_the_ladder_and_the_exemption(w):
    r = typed(w["client"], {"stcg": 500000, "ltcg": 1500000})
    assert r.status_code == 200, r.text
    d = r.json()
    y = d["year"]
    assert d["typed"] is True and d["sample"] is False and d["label"] == "FY 2026-27"
    assert y["stcg"]["net"] == 500000 and y["ltcg"]["net"] == 1500000
    assert y["exemption"]["used"] == 125000 and y["ltcg_taxable"] == 1375000
    a = d["advance"]
    # the ₹4 lakh basic exemption is used up by the short-term gain first: 20% of 1,00,000 + 12.5% of 13,75,000, plus 4% cess
    assert a["tax"] == pytest.approx((20000 + 171875) * 1.04, abs=1) and a["due"]
    assert [i["pct"] for i in a["instalments"]] == [0.15, 0.45, 0.75, 1.0]
    assert [i["required"] for i in a["instalments"]] == pytest.approx([round(p * a["tax"], 2) for p in (0.15, 0.45, 0.75, 1.0)], abs=0.02)
    assert a["by_dec"]["label"] == "15 Dec 2026"


def test_tds_comes_off_before_the_instalments(w):
    base = typed(w["client"], {"stcg": 500000, "ltcg": 1500000}).json()["advance"]
    with_tds = typed(w["client"], {"stcg": 500000, "ltcg": 1500000, "tds": 30000}).json()
    a = with_tds["advance"]
    assert a["instalments"][3]["required"] == pytest.approx(base["tax"] - 30000, abs=1) and with_tds["tds"] == 30000
    small = typed(w["client"], {"stcg": 450000, "tds": 5000}).json()["advance"]
    assert small["due"] is False                       # under the ₹10,000 at which advance tax starts


def test_losses_and_business_income_are_read(w):
    d = typed(w["client"], {"stcg": -20000, "business": 1500000}).json()
    assert d["year"]["stcg"]["net"] == -20000 and d["year"]["fno"]["net"] == 1500000 and d["advance"]["tax"] > 0


def test_nothing_typed_is_no_advance_tax(w):
    d = typed(w["client"], {}).json()
    assert d["advance"]["tax"] == 0 and d["advance"]["due"] is False


def test_bad_numbers_are_refused_in_plain_words(w):
    for body in ({"tds": -1}, {"stcg": 1e12}, {"ltcg": "abc"}):
        r = typed(w["client"], body)
        assert r.status_code in (400, 422), (body, r.text)
    with pytest.raises(Exception):
        tax_tryout.typed(float("nan"), 0, 0, 0)


def test_nothing_is_stored_and_it_uses_the_sample_limit_not_the_file_limit(w, monkeypatch):
    before = settings_snapshot(w)
    for _ in range(tax_tryout.PER_ADDRESS_PER_HOUR + 2):
        assert typed(w["client"], {"stcg": 1000}).status_code == 200          # the file limit (8) does not count it
    assert settings_snapshot(w) == before
    monkeypatch.setattr(tax_tryout, "SAMPLE_PER_HOUR", 3)
    tax_tryout._samples.clear()
    codes = [typed(w["client"], {"stcg": 1}, ip="203.0.113.50").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_the_typed_figures_equal_a_file_with_the_same_gains(w):
    """Typed amounts give the tax the sample's own code gives for sales of the same size (one long-term sale, as the sample has)."""
    got = tax_tryout.typed(0, 500000, 0, 0, today=date(2026, 12, 3))
    trades = [{"d": "2024-04-01", "side": "B", "qty": 1.0, "price": 1.0, "symbol": "X", "name": "X", "isin": "", "src": "tradebook", "t": ""},
              {"d": "2026-04-02", "side": "S", "qty": 1.0, "price": 500001.0, "symbol": "X", "name": "X", "isin": "", "src": "tradebook", "t": ""}]
    assert got["advance"]["tax"] == tax_tryout.work_out(trades, [], {}, date(2026, 12, 3))["advance"]["tax"]


def test_the_sample_is_the_ads_ladder_16900_in_four_plain_shares(w):
    """(conv129) The landing's first screen and the ad show this ladder; the sample's own working must give the same figures."""
    d = w["client"].get("/public/tax-tryout/sample").json()
    a = d["advance"]
    assert a["tax"] == 16900
    assert [i["required"] for i in a["instalments"]] == [2535, 7605, 12675, 16900]
    assert [i["label"][:6] for i in a["instalments"]] == ["15 Jun", "15 Sep", "15 Dec", "15 Mar"]
