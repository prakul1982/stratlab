"""bt114 (report 025 and 026): the backtest's tax estimate sets losses off and carries them forward as the Tax report does, and
the unseen-years and nearby-settings checks are about the return above buying and holding. Each test fails on main."""
import pytest

from app.engine import costs as C

T0 = "T00:00:00+05:30"


def trade(entry, exit_, pnl):
    return {"entry_t": entry + T0, "exit_t": exit_ + T0, "pnl": pnl, "qty": 0, "entry": 0, "exit": 0}


# ---------- 025: loss set-off and carry-forward ----------
def test_a_loss_is_carried_forward_for_eight_years_and_no_longer():
    # a ₹1,00,000 short-term loss sold in FY 2016-17, a ₹50,000 short-term gain sold in FY 2025-26 (9 years on): the loss has lapsed,
    # so 20% of ₹50,000 = ₹10,000 is due (main carried it for ever and said ₹0)
    lapsed = [trade("2016-07-01", "2016-08-01", -100_000), trade("2025-06-02", "2025-07-01", 50_000)]
    assert C.tax_estimate("in_eq", lapsed)["amount"] == pytest.approx(10_000)
    # sold in FY 2017-18 (8 years before FY 2025-26): still set off, nothing due
    held = [trade("2017-07-01", "2017-08-01", -100_000), trade("2025-06-02", "2025-07-01", 50_000)]
    assert C.tax_estimate("in_eq", held)["amount"] == 0


def test_intraday_is_its_own_speculative_bucket_with_four_years():
    # opened and closed on one day: speculative business income. A ₹30,000 intraday loss in FY 2025-26 doesn't reduce the tax on a
    # ₹50,000 short-term gain (main netted it: ₹4,000 instead of ₹10,000), and is set off only against later intraday profit
    trades = [trade("2025-06-02", "2025-06-02", -30_000), trade("2025-07-01", "2025-08-01", 50_000)]
    got = C.tax_estimate("in_eq", trades)
    assert got["amount"] == pytest.approx(10_000)
    assert got["years"][0]["speculative"] == -30_000
    # next year ₹50,000 intraday profit, ₹30,000 absorbed: ₹20,000 income at the slab rate, not in the figure
    later = trades + [trade("2026-06-01", "2026-06-01", 50_000)]
    again = C.tax_estimate("in_eq", later)
    assert again["amount"] == pytest.approx(10_000)
    assert again["years"][-1]["speculative_taxable"] == 20_000
    assert any("carried forward for 4 years" in s for s in again["steps"])
    # five years on, the intraday loss has lapsed
    late = [trade("2025-06-02", "2025-06-02", -30_000), trade("2030-06-03", "2030-06-03", 50_000)]
    assert C.tax_estimate("in_eq", late)["years"][-1]["speculative_taxable"] == 50_000


def test_intraday_runs_give_the_speculative_steps_and_no_tax_figure():
    got = C.tax_estimate("in_eq_mis", [trade("2025-06-02", "2025-06-02", -30_000), trade("2026-06-01", "2026-06-01", 50_000)])
    assert got["amount"] is None and "speculative" in got["note"]
    assert got["years"][-1]["speculative_taxable"] == 20_000
    assert any("set off ₹30,000" in s for s in got["steps"])


def test_the_steps_are_in_plain_words_year_by_year():
    # FY 2024-25: ₹1,90,000 long-term gain (sold after 23 Jul 2024): ₹1.25 lakh exempt, ₹65,000 at 12.5% = ₹8,125 (the old estimate had no steps)
    got = C.tax_estimate("in_eq", [trade("2022-01-03", "2024-09-02", 190_000)])
    assert got["amount"] == pytest.approx(8_125)
    text = " ".join(got["steps"])
    assert "FY 2024-25" in text and "₹1,25,000 of long-term gains is exempt" in text and "estimated tax ₹8,125" in text
