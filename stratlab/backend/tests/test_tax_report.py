"""Tax report: reading each broker's tradebook and tax P&L, FIFO matching, every tax rule (12-month boundary, the
23 July 2024 rate change, financial-year edges, the exemption, set-off and carry forward, grandfathering, the old
section 10(38) exemption, intraday, bonuses and splits, charges), combining files without duplicates, the page and
its downloads, privacy and deletion, and odd or hostile files."""
import base64
import random
from pathlib import Path

import pytest

from app import db, holdings_file as hf, tax_export, tax_lots as T
from app.engine.costs import IN_LTCG, IN_LTCG_EXEMPT, IN_STCG
from tests import tradebook_maker, world

FIX = Path(__file__).parent / "fixtures" / "tradebooks"
PRO, FREE = world.headers("pro-token"), world.headers("free-token")
TODAY = "2026-10-04"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def upload(c, name: str, data: bytes | None = None, headers=PRO, mode="add"):
    raw = data if data is not None else (FIX / name).read_bytes()
    return c.post("/tax/import", headers=headers, json={"filename": name, "data": base64.b64encode(raw).decode(), "mode": mode})


def b(d, qty, price, key="A", **kw):
    return {"d": d, "side": "B", "qty": qty, "price": price, "sym": key, **kw}


def s(d, qty, price, key="A", **kw):
    return {"d": d, "side": "S", "qty": qty, "price": price, "sym": key, **kw}


def realised(trades, **kw):
    return T.compute(trades, today=TODAY, **kw)["realised"]


def fy(trades, year, **kw):
    c = T.compute(trades, today=TODAY, **kw)
    return T.year(year, c["realised"], c["intraday"])


# ---------- the rules ----------
def test_rates_come_from_the_shared_costs_module():
    assert (IN_STCG, IN_LTCG, IN_LTCG_EXEMPT) == (0.20, 0.125, 125000)
    assert T.rates("2024-07-22") == (0.15, 0.10) and T.rates("2024-07-23") == (IN_STCG, IN_LTCG)
    assert T.rates("2018-03-31") == (0.15, 0.0) and T.rates("2018-04-01") == (0.15, 0.10)


def test_financial_year_edges():
    assert T.fy_of("2025-03-31") == 2024 and T.fy_of("2025-04-01") == 2025 and T.fy_of("2024-01-01") == 2023
    assert T.fy_label(2024) == "FY 2024-25" and T.fy_label(1999) == "FY 1999-00"
    assert T.exemption(2024) == 125000 and T.exemption(2023) == 100000 and T.exemption(2018) == 100000 and T.exemption(2017) == 0


def test_twelve_months_is_short_term_a_day_more_is_long_term():
    r = realised([b("2023-07-22", 2, 100), s("2024-07-22", 1, 150), s("2024-07-23", 1, 150)])
    assert [x["term"] for x in r] == ["ST", "LT"]
    assert T.long_from("2023-07-22") == "2024-07-23"


def test_a_leap_day_buy():
    assert not T.long_term("2024-02-29", "2025-02-28") and T.long_term("2024-02-29", "2025-03-01")
    assert T.long_from("2024-02-29") == "2025-03-01"


def test_the_23_july_2024_switch_short_term():
    y = fy([b("2024-05-01", 2, 100), s("2024-07-22", 1, 200), s("2024-07-23", 1, 200)], 2024)
    got = {x["key"]: x for x in y["buckets"]}
    assert got["st_old"]["taxable"] == 100 and got["st_old"]["tax"] == 15.0          # 15% before
    assert got["st_new"]["taxable"] == 100 and got["st_new"]["tax"] == 20.0          # 20% from the 23rd
    assert y["tax"] == 35.0 and y["tax_with_cess"] == 36.4


def test_the_23_july_2024_switch_long_term_and_the_new_exemption():
    trades = [b("2020-01-01", 2, 100), s("2024-07-22", 1, 200_100), s("2024-07-23", 1, 100_100)]
    y = fy(trades, 2024)
    got = {x["key"]: x for x in y["buckets"]}
    # 2,00,000 at 10% and 1,00,000 at 12.5%; the ₹1.25 lakh goes against the 12.5% gains first, then 25,000 of the 10%
    assert got["lt_new"]["exempt"] == 100_000 and got["lt_new"]["tax"] == 0
    assert got["lt_old"]["exempt"] == 25_000 and got["lt_old"]["taxable"] == 175_000 and got["lt_old"]["tax"] == 17_500
    assert y["exemption"] == {"limit": 125000.0, "used": 125000.0, "left": 0.0}


def test_the_old_exemption_of_one_lakh():
    y = fy([b("2020-01-01", 1, 100), s("2023-06-01", 1, 150_100)], 2023)
    assert y["exemption"]["limit"] == 100000 and y["buckets"][0]["taxable"] == 50_000 and y["tax"] == 5000


def test_fiscal_year_boundary_splits_the_exemption():
    trades = [b("2020-01-01", 2, 100), s("2025-03-31", 1, 125_100), s("2025-04-01", 1, 125_100)]
    a, b_ = fy(trades, 2024), fy(trades, 2025)
    assert a["ltcg"]["gains"] == b_["ltcg"]["gains"] == 125_000 and a["tax"] == b_["tax"] == 0   # one exemption each year


def test_long_term_gains_before_april_2018_were_exempt():
    y = fy([b("2015-01-01", 1, 100), s("2018-03-15", 1, 500)], 2017)
    assert y["exempt_old"] == 400 and y["tax"] == 0 and y["buckets"] == []


def test_short_term_losses_against_long_term_gains_but_not_the_reverse():
    # ST loss of 50,000 wipes ST gains of 20,000 and then 30,000 of LT gains
    y = fy([b("2024-05-01", 1, 70_000, "X"), s("2024-09-01", 1, 20_000, "X"), b("2024-05-01", 1, 0, "Y"), s("2024-09-01", 1, 20_000, "Y"),
            b("2020-01-01", 1, 0, "Z"), s("2024-09-01", 1, 200_000, "Z")], 2024)
    lt = next(x for x in y["buckets"] if x["key"] == "lt_new")
    assert lt["after_setoff"] == 170_000 and lt["exempt"] == 125_000 and lt["tax"] == 45_000 * IN_LTCG
    assert y["carry_forward"] == {"st": 0, "lt": 0}
    # an LT loss doesn't touch ST gains: it is carried forward instead
    y = fy([b("2020-01-01", 1, 50_000, "X"), s("2024-09-01", 1, 10_000, "X"), b("2024-05-01", 1, 0, "Y"), s("2024-09-01", 1, 30_000, "Y")], 2024)
    assert y["tax"] == 30_000 * IN_STCG and y["carry_forward"] == {"st": 0, "lt": 40_000}
    assert any("carry forward" in st for st in y["steps"])


def test_losses_go_against_the_highest_rate_first():
    y = fy([b("2024-04-02", 1, 0, "X"), s("2024-06-01", 1, 10_000, "X"), b("2024-04-02", 1, 0, "Y"), s("2024-09-01", 1, 10_000, "Y"),
            b("2024-04-02", 1, 5000, "Z"), s("2024-10-01", 1, 0.01, "Z")], 2024)
    got = {x["key"]: x for x in y["buckets"]}
    assert got["st_new"]["after_setoff"] < 5001 and got["st_old"]["after_setoff"] == 10_000


def _bucket_row(bucket, gain, term="LT"):
    return {"key": "X", "bucket": bucket, "gain": gain, "term": term, "sold": "2024-09-01", "fy": 2024, "sale": 0, "gf": None,
            "cost": 0, "bought": "2020-01-01", "qty": 1, "bonus": False}


def test_long_term_losses_go_against_the_12_5_percent_gains_with_no_exemption_first():
    # lt_new 1,00,000 + fund lt_112 1,00,000, LT loss 1,00,000: against lt_112, and the exemption covers lt_new -> no tax
    y = T.year(2024, [_bucket_row("lt_new", 100_000), _bucket_row("lt_112", 100_000), _bucket_row("lt_new", -100_000)], [])
    got = {x["key"]: x for x in y["buckets"]}
    assert got["lt_112"]["after_setoff"] == 0 and got["lt_new"]["after_setoff"] == 100_000 and got["lt_new"]["exempt"] == 100_000
    assert y["tax"] == 0                                    # was 12,500 with lt_new first
    # an ST loss left after ST gains takes the same order
    y = T.year(2024, [_bucket_row("lt_new", 100_000), _bucket_row("lt_112", 100_000), _bucket_row("st_new", -100_000, "ST")], [])
    assert y["tax"] == 0 and {x["key"]: x["after_setoff"] for x in y["buckets"]}["lt_112"] == 0


def test_losses_carry_forward_into_later_years_in_the_report():
    # FY 2023-24 LT loss 5,000; FY 2024-25 LT gain 1,40,000: 1,35,000 - 1,25,000 exempt = 10,000 at 12.5% = 1,250
    trades = [b("2020-01-01", 1, 10_000, "X"), s("2023-06-01", 1, 5_000, "X"), b("2020-01-01", 1, 0, "Y"), s("2024-09-01", 1, 140_000, "Y")]
    r = T.report(trades, {}, {}, {}, [], "2025-06-01")
    ys = {y["fy"]: y for y in r["years"]}
    assert ys[2023]["carry_forward"] == {"st": 0, "lt": 5_000}
    y = ys[2024]
    assert y["brought_forward"] == [{"fy": 2023, "label": "FY 2023-24", "kind": "lt", "amt": 5_000, "used": 5_000, "left": 0}]
    lt = next(x for x in y["buckets"] if x["key"] == "lt_new")
    assert lt["after_setoff"] == 135_000 and lt["taxable"] == 10_000 and y["tax"] == 1_250
    assert any(st.startswith("Brought forward from FY 2023-24: long-term loss of ₹5,000") for st in y["steps"])
    assert ys[2025]["brought_forward"] == []                 # all used
    # a capital loss is carried 8 years only: FY 2015-16's short-term loss is gone by FY 2024-25
    r = T.report([b("2015-05-01", 1, 10_000, "X"), s("2015-09-01", 1, 5_000, "X"), b("2024-05-01", 1, 0, "Y"), s("2024-09-01", 1, 10_000, "Y")],
                 {}, {}, {}, [], "2025-06-01")
    y = next(y for y in r["years"] if y["fy"] == 2024)
    assert y["brought_forward"] == [] and y["tax"] == 2_000


def test_intraday_and_business_losses_carry_forward_against_their_own_income():
    fno = lambda fy_, pnl: {"seg": "fno", "fy": fy_, "first": f"{fy_}-05-01", "last": f"{fy_ + 1}-03-01", "pnl": pnl, "turnover": abs(pnl),
                            "turnover_contract": abs(pnl), "charges": 0, "stt": 0, "trades": 1}
    trades = [b("2023-09-01", 1, 20_000, "I", stt=0), s("2023-09-01", 1, 10_000, "I", stt=0),     # intraday loss 10,000
              b("2024-09-02", 1, 10_000, "I", stt=0), s("2024-09-02", 1, 40_000, "I", stt=0)]     # intraday profit 30,000
    r = T.report(trades, {}, {}, {}, [], "2025-06-01", business=[fno(2023, -50_000), fno(2024, 20_000)],
                 inputs={2023: {"other": 6_00_000, "salary": 6_00_000}, 2024: {"other": 6_00_000, "salary": 6_00_000}})
    ys = {y["fy"]: y for y in r["years"]}
    assert ys[2023]["total"]["carry_forward"] == {"speculative": 10_000, "business": 50_000}     # none against salary
    t = ys[2024]["total"]
    # intraday loss against the intraday profit (30,000 -> 20,000); business loss against F&O 20,000, then intraday 20,000
    assert [(p["kind"], p["used"], p["left"]) for p in t["brought_forward"]] == [("speculative", 10_000, 0), ("business", 40_000, 10_000)]
    assert t["income"]["normal"] == 6_00_000 - 75_000          # salary less the standard deduction only
    assert any(st.startswith("Brought forward from FY 2023-24: intraday (speculative) loss of ₹10,000") for st in t["steps"])
    # what's left is carried on: 10,000 of business loss into FY 2025-26
    assert [(p["kind"], p["amt"]) for p in ys[2025]["total"]["brought_forward"]] == [("business", 10_000)]


def test_the_share_gains_tax_is_labelled_before_the_basic_exemption_and_rebate():
    y = fy([b("2024-05-01", 1, 0), s("2024-09-01", 1, 10_000)], 2024)
    labels = [a for a, _ in tax_export.summary_lines(y)]
    assert "Tax on share gains, before basic exemption, rebate, surcharge and cess" in labels


def test_fifo_across_lots_and_charges():
    r = realised([b("2023-01-02", 10, 100, charges=20), b("2024-01-02", 10, 110, charges=10), s("2024-06-01", 15, 120, charges=30)])
    assert [(x["qty"], x["term"]) for x in r] == [(10, "LT"), (5, "ST")]
    assert r[0]["cost"] == 1020 and r[0]["sale"] == 1200 - 20 and r[0]["gain"] == 160    # charges on both sides
    assert r[1]["cost"] == 555 and r[1]["sale"] == 600 - 10


def test_intraday_is_apart_and_only_the_overlap():
    c = T.compute([b("2024-09-02", 30, 100), s("2024-09-02", 20, 105), s("2024-12-02", 10, 90)], today=TODAY)
    assert c["intraday"] == [{"key": "A", "d": "2024-09-02", "fy": 2024, "qty": 20, "buy": 2000, "sell": 2099.475, "pnl": pytest.approx(99.475),
                               "diff": 100, "turnover": 100, "stt": 0.525, "stt_est": True}]            # no STT in the trades: 0.025% of 2100, estimated; the difference before it is 100
    assert [(x["qty"], x["gain"]) for x in c["realised"]] == [(10, -100)]                # the rest was delivery
    y = T.year(2024, c["realised"], c["intraday"])
    assert y["intraday"]["pnl"] == 99.47 and y["stcg"]["losses"] == 100                   # not mixed into capital gains


def test_intraday_deducts_the_stt_in_the_file_for_the_matched_quantity_only():
    c = T.compute([b("2024-09-02", 30, 100, stt=0), s("2024-09-02", 20, 105, stt=4), s("2024-09-02", 10, 105, stt=2)], today=TODAY)
    [i] = c["intraday"]
    assert (i["qty"], i["stt"], i["stt_est"], i["sell"], i["pnl"]) == (30, 6, False, 3144, 144)
    c = T.compute([b("2024-09-02", 20, 100), s("2024-09-02", 30, 105, stt=6), s("2024-12-02", 5, 90)], today=TODAY)
    [i] = c["intraday"]
    assert (i["qty"], i["stt"], i["stt_est"]) == (20, 4, False)                          # 20 of the 30 sold
    assert T.year(2024, c["realised"], c["intraday"])["intraday"]["stt_estimated"] is False


def test_delivery_gains_never_deduct_stt():
    base = [b("2023-01-02", 10, 100), s("2024-06-01", 10, 120)]
    with_stt = [dict(t, stt=50) for t in base]
    assert realised(with_stt) == realised(base) and realised(base)[0]["gain"] == 200
    assert T.compute(with_stt, today=TODAY)["intraday"] == []


def test_a_mixed_day_takes_stt_off_the_intraday_part_only():
    c = T.compute([b("2023-01-02", 10, 100), b("2024-09-02", 5, 100, stt=0), s("2024-09-02", 15, 110, stt=3.3)], today=TODAY)
    [i] = c["intraday"]
    assert (i["qty"], round(i["stt"], 6), i["pnl"]) == (5, 1.1, pytest.approx(48.9))               # 5 of the 15 sold
    [r] = c["realised"]
    assert r["qty"] == 10 and r["gain"] == 100 and r["sale"] == 1100                     # delivery part: no STT off


def test_a_sale_with_no_buy_in_the_files():
    c = T.compute([b("2024-01-01", 5, 100), s("2024-02-01", 8, 120)], today=TODAY)
    assert c["realised"][0]["qty"] == 5 and c["unmatched"] == [{"key": "A", "d": "2024-02-01", "qty": 3, "sale": 360}]


PNL_ID = "pnl:2024-05-01:2024-09-01:10:100.0000:150.0000"


def test_a_sale_in_both_a_tradebook_and_a_tax_pnl_file_counts_once():
    tb = [b("2024-05-01", 10, 100, "X", src="trades", tid="t1"), s("2024-09-01", 10, 150, "X", src="trades", tid="t2")]
    pnl = [b("2024-05-01", 10, 100, "X", src="pnl", tid=PNL_ID + ":b"), s("2024-09-01", 10, 150, "X", src="pnl", tid=PNL_ID + ":s")]
    merged, added, dup = T.merge(tb, pnl)
    assert (added, dup) == (2, 0)                              # different ids, so the merge keeps both
    c = T.compute(merged, today=TODAY)
    assert [(r["qty"], r["gain"]) for r in c["realised"]] == [(10, 500)] and c["open"] == [] and c["unmatched"] == []
    y = T.year(2024, c["realised"], c["intraday"])
    assert y["stcg"]["gains"] == 500 and y["tax"] == 100
    assert [(r["qty"], r["gain"]) for r in realised(T.merge(pnl, tb)[0])] == [(10, 500)]      # the other order of upload


def test_a_tradebook_buy_sold_only_in_a_tax_pnl_file_isnt_left_open():
    pid = "pnl:2024-05-01:2025-06-02:10:100.0000:150.0000"
    # the tradebook has the buy (and another); the sale is only in the next year's tax P&L
    c = T.compute([b("2024-05-01", 10, 100, "X", src="trades", tid="t1"), b("2024-06-03", 5, 120, "X", src="trades", tid="t3"),
                   b("2024-05-01", 10, 100, "X", src="pnl", tid=pid + ":b"), s("2025-06-02", 10, 150, "X", src="pnl", tid=pid + ":s")], today=TODAY)
    assert [(r["bought"], r["qty"], r["gain"], r["term"]) for r in c["realised"]] == [("2024-05-01", 10, 500, "LT")]
    assert [(l["d"], l["qty"]) for l in c["open"]] == [("2024-06-03", 5)] and c["unmatched"] == []
    # the tradebook has the sale but not its buy (older than the tradebook): the P&L line's buy is used, once
    c = T.compute([b("2023-01-02", 10, 100, "X", src="pnl", tid=PNL_ID.replace("2024-05-01", "2023-01-02") + ":b"),
                   s("2024-09-01", 10, 150, "X", src="pnl", tid=PNL_ID.replace("2024-05-01", "2023-01-02") + ":s"),
                   s("2024-09-01", 10, 150, "X", src="trades", tid="t2")], today=TODAY)
    assert [(r["bought"], r["qty"], r["gain"]) for r in c["realised"]] == [("2023-01-02", 10, 500)] and c["unmatched"] == []


def pnl_line(bd, sd, q, bp, sp, key="X", fmv=None, charges=0.0, stt=None):
    """A tax P&L line as holdings_file reads it: a buy and its sale, ids ending :b and :s."""
    i = f"pnl:{bd}:{sd}:{q:g}:{bp:.4f}:{sp:.4f}"
    return [b(bd, q, bp, key, src="pnl", tid=i + ":b", fmv=fmv, charges=0.0, t=""),
            s(sd, q, sp, key, src="pnl", tid=i + ":s", charges=charges, stt=stt, t="")]


def tb_row(side, d, q, p, tid, key="X", **kw):
    return {"d": d, "side": side, "qty": q, "price": p, "sym": key, "src": "trades", "tid": tid, "charges": 0.0, **kw}


def test_a_tax_pnl_line_after_a_split_is_counted_by_the_tradebook_in_its_own_shares():
    # 100 bought at 100, a 1:5 split, 200 of the 500 sold: the P&L line says 200 (shares of the sale day)
    acts = {"X": [{"kind": "split", "factor": 5.0, "ex_date": "2025-03-01", "id": "s"}]}
    tb = [tb_row("B", "2025-01-10", 100, 100, "a"), tb_row("S", "2025-06-10", 200, 30, "b")]
    c = T.compute(pnl_line("2025-01-10", "2025-06-10", 200, 20, 30) + tb, actions=acts, today=TODAY)
    assert [(r["bought"], r["qty"], r["gain"]) for r in c["realised"]] == [("2025-01-10", 200, 2000)]
    assert [(l["d"], l["qty"], l["cost"]) for l in c["open"]] == [("2025-01-10", 300, 6000)] and c["unmatched"] == []
    # a later sale only in the tradebook comes out of the same lot, not unmatched
    c = T.compute(pnl_line("2025-01-10", "2025-06-10", 200, 20, 30) + tb + [tb_row("S", "2025-07-10", 100, 32, "c")],
                  actions=acts, today=TODAY)
    assert [(r["sold"], r["qty"], r["gain"]) for r in c["realised"]] == [("2025-06-10", 200, 2000), ("2025-07-10", 100, 1200)]
    assert [(l["qty"], l["cost"]) for l in c["open"]] == [(200, 4000)] and c["unmatched"] == []
    # a reverse split (10 to 1): the line's 5 shares are 50 of the tradebook's
    acts = {"X": [{"kind": "split", "factor": 0.1, "ex_date": "2025-03-01", "id": "s"}]}
    c = T.compute(pnl_line("2025-01-10", "2025-06-10", 5, 100, 120) + [tb_row("B", "2025-01-10", 100, 10, "a"),
                  tb_row("S", "2025-06-10", 5, 120, "b")], actions=acts, today=TODAY)
    assert [(r["qty"], r["gain"]) for r in c["realised"]] == [(5, 100)] and [(l["qty"], l["cost"]) for l in c["open"]] == [(5, 500)]
    # without the tradebook's sale the line stays as the broker matched it, and takes 40 of the 200 bought
    c = T.compute(pnl_line("2025-01-10", "2025-06-10", 200, 20, 30) + [tb_row("B", "2025-01-10", 200, 100, "a")],
                  actions={"X": [{"kind": "split", "factor": 5.0, "ex_date": "2025-03-01", "id": "s"}]}, today=TODAY)
    assert [(r["qty"], r["gain"]) for r in c["realised"]] == [(200, 2000)]
    assert [(l["qty"], l["cost"]) for l in c["open"]] == [(800, 16000)]


def test_bonus_shares_on_their_own_tax_pnl_line_leave_nothing_open():
    acts = {"X": [{"kind": "bonus", "ratio": [1, 1], "factor": 2.0, "ex_date": "2025-03-01", "id": "b"}]}
    tb = [tb_row("B", "2025-01-10", 100, 100, "a"), tb_row("S", "2025-06-10", 200, 80, "b")]
    lines = pnl_line("2025-01-10", "2025-06-10", 100, 100, 80) + pnl_line("2025-03-01", "2025-06-10", 100, 0.0001, 80)
    c = T.compute(lines + tb, actions=acts, today=TODAY)
    assert c["open"] == [] and c["unmatched"] == []
    assert sorted((r["bought"], r["qty"], r["gain"], r["bonus"]) for r in c["realised"]) == [
        ("2025-01-10", 100, -2000, False), ("2025-03-01", 100, 8000, True)]
    # the broker's line with the bonus shares in it (200 from the first buy) is counted once too
    c = T.compute(pnl_line("2025-01-10", "2025-06-10", 200, 50, 80) + tb, actions=acts, today=TODAY)
    assert c["open"] == [] and c["unmatched"] == [] and sum(r["qty"] for r in c["realised"]) == 200


def test_a_tax_pnl_lines_fmv_and_charges_go_to_the_tradebook_fills_that_count_it():
    tb = [tb_row("B", "2017-06-01", 10, 100, "a"), tb_row("S", "2025-06-10", 10, 200, "b")]
    line = pnl_line("2017-06-01", "2025-06-10", 10, 100, 200, fmv=120, charges=15.0, stt=20.0)
    c = T.compute(line + tb, today=TODAY)
    r = c["realised"]
    assert [(x["qty"], x["gf"], x["cost"]) for x in r] == [(10, "applied", 1200)]
    assert r[0]["gain"] == pytest.approx(800 - 15)                      # the line's charges, which the tradebook hadn't
    assert T.fmv_in_files(line + tb) == {"X"} and T.fmv_in_files(tb) == set()
    # the tradebook's own charges and value are kept
    tb2 = [tb_row("B", "2017-06-01", 10, 100, "a", fmv=130), {**tb_row("S", "2025-06-10", 10, 200, "b"), "charges": 5.0}]
    r = T.compute(line + tb2, today=TODAY)["realised"]
    assert r[0]["cost"] == 1300 and r[0]["gain"] == pytest.approx(700 - 5)
    # the files themselves aren't changed
    assert "fmv" not in tb[0] and tb[1]["charges"] == 0.0
    # across a split the value is in the tradebook's shares: 60 a share of the line's is 120 one bought before 1:2
    acts = {"X": [{"kind": "split", "factor": 2.0, "ex_date": "2020-01-01", "id": "s"}]}
    r = T.compute(pnl_line("2017-06-01", "2025-06-10", 20, 50, 100, fmv=60) + tb, actions=acts, today=TODAY)["realised"]
    assert [(x["qty"], x["gf"], x["cost"]) for x in r] == [(20, "applied", 1200)]


def test_tradebook_times_keep_am_and_pm_and_the_duplicate_check_still_matches_saved_fills():
    csv = (b"symbol,isin,trade_date,exchange,segment,trade_type,quantity,price,order_execution_time\n"
           b"INFY,INE009A01021,2025-06-10,NSE,EQ,sell,100,200,2025-06-10 09:30:00 AM\n"
           b"INFY,INE009A01021,2025-06-10,NSE,EQ,buy,100,200,2025-06-10 02:15:00 PM\n"
           b"INFY,INE009A01021,2022-01-03,NSE,EQ,buy,100,100,2022-01-03 11:00:00 AM\n")
    got = hf.parse_trades(csv, "tradebook.csv")["trades"]
    assert [(t["d"], t["side"], t["t"]) for t in got] == [("2025-06-10", "S", "09:30:00"), ("2025-06-10", "B", "14:15:00"),
                                                          ("2022-01-03", "B", "11:00:00")]
    c = T.compute([{**t, "sym": "INFY"} for t in got], today=TODAY)
    assert [(r["bought"], r["qty"], r["term"]) for r in c["realised"]] == [("2022-01-03", 100, "LT")] and c["intraday"] == []
    assert [(l["d"], l["qty"]) for l in c["open"]] == [("2025-06-10", 100)]
    # fills saved before, with the time cut at 20 characters, are the same fills
    saved = [{**t, "t": raw[:20]} for t, raw in zip(got, ("2025-06-10 09:30:00 AM", "2025-06-10 02:15:00 PM", "2022-01-03 11:00:00 AM"))]
    assert T.merge(saved, got)[1:] == (0, 3)
    assert hf.trade_time("2025-06-10T04:00:00Z") == "2025-06-10T04:00:00Z" and hf.trade_time("no time") == "no time"
    # a time with a zone is India time: 04:00 UTC is 09:30, before the 09:45 buy
    c = T.compute([b("2022-01-03", 100, 100), s("2025-06-10", 100, 200, t="2025-06-10T04:00:00Z"),
                   b("2025-06-10", 100, 200, t="2025-06-10T09:45:00+05:30")], today=TODAY)
    assert [r["qty"] for r in c["realised"]] == [100] and c["intraday"] == []


def test_a_sale_then_a_buy_the_same_day_is_not_intraday_when_the_times_say_so():
    # LTCG harvesting: 100 held since 2022, sold at 10:00 and bought back at 14:00
    c = T.compute([b("2022-01-03", 100, 100), s("2025-06-10", 100, 200, t="10:00:00"), b("2025-06-10", 100, 200, t="14:00:00")], today=TODAY)
    assert [(r["bought"], r["sold"], r["qty"], r["gain"], r["term"]) for r in c["realised"]] == [("2022-01-03", "2025-06-10", 100, 10000, "LT")]
    assert c["intraday"] == [] and [(l["d"], l["qty"], l["cost"]) for l in c["open"]] == [("2025-06-10", 100, 20000)]
    # times as brokers write them: 9:30 AM is before 1:15 PM
    c = T.compute([b("2022-01-03", 100, 100), s("2025-06-10", 100, 200, t="9:30 AM"), b("2025-06-10", 100, 200, t="1:15 PM")], today=TODAY)
    assert [r["qty"] for r in c["realised"]] == [100] and c["intraday"] == []
    # bought first, then sold: intraday, and the old lot stays
    c = T.compute([b("2022-01-03", 100, 100), b("2025-06-10", 100, 200, t="10:00"), s("2025-06-10", 100, 210, t="14:00")], today=TODAY)
    assert c["realised"] == [] and [(i["qty"], i["buy"]) for i in c["intraday"]] == [(100, 20000)]
    assert [(l["d"], l["qty"]) for l in c["open"]] == [("2022-01-03", 100)]
    # nothing held: a short sale, intraday against the later buy
    c = T.compute([s("2025-06-10", 10, 200, t="10:00"), b("2025-06-10", 10, 190, t="14:00")], today=TODAY)
    assert [(i["qty"], i["pnl"]) for i in c["intraday"]] == [(10, pytest.approx(99.5))] and c["open"] == [] and c["unmatched"] == []
    # 5 held: 5 come out of the lot, the other 5 are short and bought back; the rest of the buy opens a lot
    c = T.compute([b("2024-01-02", 5, 100), s("2025-06-10", 10, 200, t="10:00"), b("2025-06-10", 10, 190, t="14:00")], today=TODAY)
    assert [(r["qty"], r["gain"]) for r in c["realised"]] == [(5, 500)] and [i["qty"] for i in c["intraday"]] == [5]
    assert [(l["d"], l["qty"], l["cost"]) for l in c["open"]] == [("2025-06-10", 5, 950)]
    # without times: what was bought and sold that day is intraday, as before
    c = T.compute([b("2022-01-03", 100, 100), s("2025-06-10", 100, 200), b("2025-06-10", 100, 200)], today=TODAY)
    assert c["realised"] == [] and [i["qty"] for i in c["intraday"]] == [100]


def test_an_fno_file_overlapping_a_saved_one_in_part_is_left_out_with_the_dates():
    ch = lambda first, last, pnl: {"seg": "fno", "fy": 2025, "first": first, "last": last, "pnl": pnl, "turnover": 10,
                                   "turnover_contract": 5, "charges": 0.0, "stt": 0.0, "trades": 3}
    apr_sep, sep_mar = ch("2025-04-02", "2025-09-26", 100000), ch("2025-09-01", "2026-03-27", 50000)
    out, added, replaced, same, overlaps = T.merge_business([apr_sep], [sep_mar])
    assert (added, replaced, same) == (0, 0, 0) and out == [apr_sep]           # the saved figures are kept
    [o] = overlaps
    assert o["name"] == "F&O FY 2025-26" and "1 Sep 2025 to 26 Sep 2025" in o["reason"] and "isn't added" in o["reason"]
    # a file covering the saved one's dates replaces it; one inside them is already counted
    whole = ch("2025-04-01", "2026-03-31", 150000)
    assert T.merge_business([apr_sep], [whole])[:5] == ([whole], 0, 1, 0, [])
    assert T.merge_business([whole], [apr_sep])[:5] == ([whole], 0, 0, 1, [])


def test_bonus_shares_cost_nothing_and_are_held_from_the_bonus_date():
    acts = {"A": [{"kind": "bonus", "ratio": [1, 1], "factor": 2.0, "ex_date": "2024-03-01", "id": "x"}]}
    c = T.compute([b("2023-01-02", 10, 200), s("2024-06-01", 20, 150)], actions=acts, today=TODAY)
    assert [(x["qty"], x["cost"], x["term"], x["bonus"]) for x in c["realised"]] == [(10, 2000, "LT", False), (10, 0, "ST", True)]
    assert c["unmatched"] == []
    # a buy on the ex-date gets no bonus
    c = T.compute([b("2024-03-01", 10, 200)], actions=acts, today=TODAY)
    assert sum(l["qty"] for l in c["open"]) == 10


def test_a_split_keeps_cost_and_date():
    acts = {"A": [{"kind": "split", "factor": 5.0, "ex_date": "2024-03-01", "id": "y"}]}
    c = T.compute([b("2023-01-02", 10, 1000), s("2024-06-01", 50, 250)], actions=acts, today=TODAY)
    r = c["realised"]
    assert len(r) == 1 and r[0]["qty"] == 50 and r[0]["cost"] == 10_000 and r[0]["term"] == "LT" and r[0]["bought"] == "2023-01-02"
    # tax P&L lines already show it: they're left alone
    c = T.compute([b("2023-01-02", 10, 1000, src="pnl"), s("2024-06-01", 10, 1250, src="pnl")], actions=acts, today=TODAY)
    assert c["realised"][0]["qty"] == 10 and c["open"] == []


def test_grandfathering_at_the_31_jan_2018_price():
    def sale(price, fmv=150):
        return realised([b("2017-01-02", 1, 100), s("2019-06-03", 1, price)], fmv={"A": fmv})[0]
    assert sale(200)["gain"] == 50 and sale(200)["gf"] == "applied"        # cost is the higher 150
    assert sale(120)["gain"] == 0                                          # ...but no higher than the sale
    assert sale(90)["gain"] == -10                                         # actual cost when that's higher
    assert sale(200, fmv=80)["gain"] == 100                                # a lower FMV doesn't lower the cost
    missing = realised([b("2017-01-02", 1, 100), s("2019-06-03", 1, 200)])[0]
    assert missing["gf"] == "missing" and missing["gain"] == 100
    y = fy([b("2017-01-02", 1, 100), s("2019-06-03", 1, 200)], 2019)
    assert y["gf_missing"] == 1
    # bought on 1 Feb 2018: not grandfathered
    assert realised([b("2018-02-01", 1, 100), s("2019-06-03", 1, 200)], fmv={"A": 150})[0]["gf"] is None


def test_grandfathering_follows_a_split_and_a_value_from_the_file():
    acts = {"A": [{"kind": "split", "factor": 2.0, "ex_date": "2016-06-01", "id": "z"}]}
    # 1 share at 400 became 2 before 2018; the FMV is a share of 2018: 300 each
    r = realised([b("2015-01-02", 1, 400), s("2019-06-03", 2, 350)], actions=acts, fmv={"A": 300})
    assert r[0]["gf"] == "applied" and r[0]["cost"] == 600 and r[0]["gain"] == 100
    r = realised([b("2017-01-02", 2, 100, fmv=130), s("2019-06-03", 2, 200)])
    assert r[0]["cost"] == 260
    # a split going ex on 1 Feb 2018 comes after the 31 Jan valuation; a buy on 31 Jan itself is grandfathered
    acts = {"A": [{"kind": "split", "factor": 2.0, "ex_date": "2018-02-01", "id": "z"}]}
    r = realised([b("2018-01-31", 1, 400), s("2019-06-03", 2, 300)], actions=acts, fmv={"A": 500})
    assert r[0]["gf"] == "applied" and r[0]["cost"] == 500 and r[0]["gain"] == 100


def test_open_lots_below_cost_are_facts_only():
    c = T.compute([b("2025-01-10", 10, 500, "X"), b("2024-01-10", 5, 100, "Y"), b("2025-06-01", 3, 50, "Z")], today=TODAY)
    v = T.below_cost(c["open"], {"X": {"price": 400}, "Y": {"price": 150}}, "2025-10-01")
    assert [r["key"] for r in v["rows"]] == ["X"] and v["unpriced"] == 1
    x = v["rows"][0]
    assert x["loss"] == -1000 and x["term"] == "ST" and x["long_from"] == "2026-01-11" and x["days"] == 264
    assert v["st"] == -1000 and v["lt"] == 0


def test_holdings_check_flags_a_difference():
    c = T.compute([b("2024-01-10", 10, 500, "X")], today=TODAY)
    assert T.holdings_check(c["open"], [{"symbol": "X", "qty": 12}, {"symbol": "W", "qty": 1}]) == [{"key": "X", "files": 10, "holdings": 12}]
    assert T.holdings_check(c["open"], [{"symbol": "X", "qty": 10}]) == []


def test_merge_drops_duplicates_but_keeps_two_identical_fills_in_one_file():
    one = [b("2024-01-10", 10, 500, tid="1"), b("2024-01-10", 10, 500, tid="2"), b("2024-01-11", 1, 1), b("2024-01-11", 1, 1)]
    got, added, dup = T.merge([], one)
    assert added == 4 and dup == 0
    got, added, dup = T.merge(got, one)
    assert added == 0 and dup == 4 and len(got) == 4


def test_money_in_indian_style():
    assert T.money(125000) == "₹1,25,000" and T.money(-1234567.4) == "-₹12,34,567" and T.money(999) == "₹999"


# ---------- reading files ----------
def test_dates_as_brokers_write_them():
    for raw in ("2024-07-22", "2024-07-22T10:15:00", "22-07-2024", "22/07/2024 10:15 AM", "22-Jul-2024", "22 Jul 24",
                "Jul 22, 2024", "45495", "22.07.2024"):
        assert hf.day(raw) == "2024-07-22", raw
    assert hf.day("07/22/2024") == "2024-07-22"                 # month first only when the day can't be
    assert hf.day("31-02-2024") is None and hf.day("x") is None and hf.day("") is None and hf.day("99999999999") is None


def test_buy_and_sell_words():
    assert [hf.side(x) for x in ("BUY", "b", "Purchase", "Sell", "S", "sold", "SELL ", "hold", "")] == ["B", "B", "B", "S", "S", "S", "S", None, None]


def test_every_sample_tradebook_is_read():
    expect = {"zerodha_console_tradebook.csv": ("Zerodha Console", "trades", 7, 1), "groww_order_history.xlsx": ("Groww", "trades", 3, 0),
              "upstox_tradebook.csv": ("Upstox", "trades", 4, 0), "angel_one_tradebook.xlsx": ("Angel One", "trades", 2, 0),
              "icici_direct_tradebook.csv": ("ICICI Direct", "trades", 2, 0), "hdfc_securities_tradebook.xls": ("HDFC Securities", "trades", 2, 0),
              "zerodha_tax_pnl.xlsx": ("Zerodha", "pnl", 4, 0), "generic_trades.csv": ("CSV", "trades", 3, 0)}
    for name, (broker, kind, n, problems) in expect.items():
        got = hf.parse_trades((FIX / name).read_bytes(), name)
        assert (got["broker"], got["kind"], len(got["trades"]), len(got["problems"])) == (broker, kind, n, problems), name


def test_the_sample_files_are_what_the_maker_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(tradebook_maker, "DIR", tmp_path)
    monkeypatch.setattr(tradebook_maker, "ZIP_DIR", tmp_path / "taxpnl")      # checked in test_tax_zip
    tradebook_maker.write()
    for p in (p for p in tmp_path.iterdir() if p.is_file()):
        assert hf.parse_trades(p.read_bytes(), p.name) == hf.parse_trades((FIX / p.name).read_bytes(), p.name), p.name


def test_charges_without_stt_and_values_without_prices():
    angel = hf.parse_trades((FIX / "angel_one_tradebook.xlsx").read_bytes())["trades"]
    assert angel[0]["charges"] == 27.5                         # 52.30 in all less 24.80 STT
    assert angel[0]["stt"] == 24.8                             # kept apart, for intraday income
    icici = hf.parse_trades((FIX / "icici_direct_tradebook.csv").read_bytes())["trades"]
    assert icici[0]["charges"] == 42.7 and "stt" in icici[0] and icici[0]["isin"] == "INE062A01020"
    groww = hf.parse_trades((FIX / "groww_order_history.xlsx").read_bytes())["trades"]
    assert groww[0]["price"] == 410.2 and groww[0]["t"] == "10:15:00"               # "10:15 AM", on a 24-hour clock
    assert not any(t["symbol"] == "TATASTEEL" and t["side"] == "S" for t in groww)   # the cancelled order


def test_tax_pnl_lines_become_a_buy_and_a_sale_with_the_fmv():
    t = hf.parse_trades((FIX / "zerodha_tax_pnl.xlsx").read_bytes())["trades"]
    assert (t[0]["side"], t[0]["d"], t[0]["price"], t[0]["fmv"]) == ("B", "2017-06-12", 260, 310)
    assert (t[1]["side"], t[1]["d"], t[1]["price"]) == ("S", "2024-12-16", 300) and t[2]["fmv"] is None


def test_files_we_cant_use_get_a_plain_answer():
    holdings_file = (Path(__file__).parent / "fixtures" / "holdings" / "upstox_holdings.csv").read_bytes()
    for data, words in ((b"", "empty"), (b"%PDF-1.4", "PDF"), (holdings_file, "holdings file"), (b"a,b\n1,2\n", "couldn't find any trades"),
                        (b"Date,Symbol,Type,Quantity,Price\n2024-01-01,X,HOLD,1,10\n", "buy or a sale"),
                        (b"Date,Symbol,Type,Quantity,Price\nsoon,X,BUY,1,10\n", "date couldn't be read"),
                        (b"Date,Symbol,Type,Quantity,Price\n2024-01-01,X,BUY,1,\n", "No price"),
                        (b"x" * (hf.TAX_MAX_BYTES + 1), "larger than")):
        with pytest.raises(hf.FileError) as e:
            hf.parse_trades(data)
        assert words in str(e.value), words


def test_random_files_never_crash_the_reader():
    rng = random.Random(7)
    good = (FIX / "zerodha_console_tradebook.csv").read_bytes()
    for i in range(300):
        data = bytearray(good)
        for _ in range(rng.randint(1, 40)):
            data[rng.randrange(len(data))] = rng.randrange(256)
        if i % 3 == 0:
            data = bytes(rng.randrange(256) for _ in range(rng.randint(0, 400)))
        try:
            got = hf.parse_trades(bytes(data))
        except hf.FileError:
            continue
        for t in got["trades"]:
            assert t["side"] in ("B", "S") and t["qty"] > 0 and t["price"] > 0 and len(t["d"]) == 10
            T.compute(got["trades"], today=TODAY)


# ---------- through the app ----------
def test_the_report_names_the_newest_trade_date_apart_from_the_upload_time(w):
    c = w["client"]
    assert c.get("/tax", headers=PRO).json()["last_trade"] is None
    for p in sorted(FIX.iterdir()):
        assert upload(c, p.name).status_code == 200
    rep = c.get("/tax", headers=PRO).json()
    newest = max(t["d"] for t in T.load("u-pro")["trades"])
    assert rep["last_trade"] == newest and rep["last_trade"] != (rep["updated_at"] or "")[:10]


@pytest.fixture
def w_day(monkeypatch):
    """The world on a fixed day, Tuesday 27 Oct 2026 10:30 IST: the fake price history is drawn back from the market's
    "now", so a 31 Jan 2018 price looked up for grandfathering (SBIN's) moves with the day the tests run, and with it
    FY 2019-20's long-term loss. Pinned, the report's figures are the same whenever the suite runs."""
    import time_machine
    from datetime import datetime, timezone
    from tests import fake_prices
    day = datetime(2026, 10, 27, 5, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(fake_prices, "FROZEN", day)
    with time_machine.travel(day, tick=True):
        built = world.build(monkeypatch)
        yield built
        built["close"]()


def test_every_broker_combined_into_one_report(w_day):
    c = w_day["client"]
    for p in sorted(FIX.iterdir()):
        r = upload(c, p.name)
        assert r.status_code == 200, (p.name, r.text)
    rep = c.get("/tax", headers=PRO).json()
    assert rep["trades"] == 27 and len(rep["files"]) == 8 and rep["disclaimer"].startswith("An estimate")
    y = next(y for y in rep["years"] if y["fy"] == 2024)
    assert y["intraday"] == {"count": 1, "buy": 36000.0, "sell": 36290.93, "pnl": 290.93, "turnover": 300.0, "gross": 300.0, "charges": 9.07, "stt": 9.08, "stt_estimated": True}       # INFY bought and sold the same day; turnover is the 300 difference before STT (RC3M-011)
    rel = [r for r in y["rows"] if r["key"] == "RELIANCE"]
    assert [(r["qty"], r["term"], r["rate"]) for r in rel] == [(8, "LT", 0.10), (2, "LT", 0.125), (5, "LT", 0.125)]
    wipro = next(r for r in y["rows"] if r["key"] == "WIPRO")
    assert wipro["gf"] == "applied" and wipro["cost"] == 15000                                  # FMV from the tax P&L
    assert rep["fmv"]["WIPRO"]["source"] == "your file" and rep["fmv"]["SBIN"]["source"] == "looked up"
    old = next(y for y in rep["years"] if y["fy"] == 2019)
    assert old["rows"][0]["key"] == "SBIN" and old["rows"][0]["gf"] == "applied"               # ICICI's STABAN, by its ISIN
    # FY 2019-20's long-term loss (61.20) is brought forward and set off before the exemption
    assert old["carry_forward"]["lt"] == 61.2 and y["brought_forward"][0]["used"] == 61.2
    assert y["exemption"]["used"] == round(y["ltcg"]["net"] - 61.2, 2) and y["tax"] == round(y["stcg"]["net"] * IN_STCG, 2)
    assert {r["key"] for r in rep["below_cost"]["rows"]} <= {"TCS", "TATASTEEL", "ITC"}
    assert rep["names"]["NOTASTOCK"]["listed"] is False


def test_same_file_twice_adds_nothing_and_replace_starts_again(w):
    c = w["client"]
    first = upload(c, "upstox_tradebook.csv").json()
    again = upload(c, "upstox_tradebook.csv").json()
    assert first["added"] == 4 and again["added"] == 0 and again["duplicates"] == 4
    r = upload(c, "generic_trades.csv", mode="replace").json()
    assert r["report"]["trades"] == 3 and [f["name"] for f in r["report"]["files"]] == ["generic_trades.csv"]
    assert r["not_listed"] == ["NOTASTOCK"]


def test_problems_are_listed_with_lines(w):
    r = upload(w["client"], "zerodha_console_tradebook.csv").json()
    assert r["problem_count"] == 1 and r["problems"][0]["line"] == 9 and "Futures" in r["problems"][0]["reason"]
    bad = upload(w["client"], "x.csv", b"hello")
    assert bad.status_code == 400 and "couldn't find any trades" in bad.json()["detail"]["message"].lower() or "trades" in bad.text


def test_own_fmv_is_used_and_can_be_cleared(w):
    c = w["client"]
    upload(c, "icici_direct_tradebook.csv")
    r = c.put("/tax/fmv", headers=PRO, json={"symbol": "SBIN", "fmv": 310}).json()
    row = next(y for y in r["years"] if y["fy"] == 2019)["rows"][0]
    assert r["fmv"]["SBIN"] == {"value": 310, "source": "yours"} and row["cost"] == 31000
    r = c.put("/tax/fmv", headers=PRO, json={"symbol": "SBIN", "fmv": None}).json()
    assert r["fmv"]["SBIN"]["source"] == "looked up"
    assert c.put("/tax/fmv", headers=PRO, json={"symbol": "ITC", "fmv": 100}).status_code == 404


def test_holdings_are_compared(w):
    c = w["client"]
    c.post("/holdings/import", headers=PRO, json={"filename": "h.csv", "data": base64.b64encode(b"Symbol,Quantity,Average price\nTCS,5,3600\n").decode()})
    rep = upload(c, "zerodha_console_tradebook.csv").json()["report"]
    # 2 bought, and 2 more from the 1:1 bonus going ex today in the fake world's corporate actions
    assert rep["holdings_check"] == [{"key": "TCS", "files": 4, "holdings": 5}]


def test_downloads(w):
    c = w["client"]
    upload(c, "zerodha_console_tradebook.csv")
    csv_ = c.get("/tax/export?fy=2024&format=csv", headers=PRO)
    assert csv_.status_code == 200 and "attachment" in csv_.headers["content-disposition"] and "FY-2024-25" in csv_.headers["content-disposition"]
    text = csv_.text
    assert "not tax advice" in text and "RELIANCE,INE002A01018,2023-05-10,2024-06-14,8" in text
    book = c.get("/tax/export?fy=2024&format=xlsx", headers=PRO)                # web246: the same lines as an Excel file, numbers as numbers
    assert book.status_code == 200 and book.content[:2] == b"PK" and 'FY-2024-25.xlsx' in book.headers["content-disposition"]
    import zipfile
    sheet = zipfile.ZipFile(__import__("io").BytesIO(book.content)).read("xl/worksheets/sheet1.xml").decode()
    assert "INE002A01018" in sheet and "<v>8</v>" in sheet and "not tax advice" in sheet
    pdf = c.get("/tax/export?fy=2024&format=pdf", headers=PRO)
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"
    from pypdf import PdfReader
    import io
    words = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "FY 2024-25" in words and "not tax advice" in words and "Set-off rules" in words
    assert c.get("/tax/export?fy=1800&format=csv", headers=PRO).status_code == 422
    empty = c.get("/tax/export?fy=2010&format=pdf", headers=PRO)
    assert empty.status_code == 200


def test_csv_cells_are_not_formulas():
    y = T.year(2024, [], [])
    out = tax_export.to_csv(y, [{"key": "=HYPERLINK(1)", "bought": "2024-01-01", "sold": "2024-05-01", "qty": 1, "cost": 1, "sale": 2,
                                 "gain": 1, "term": "ST", "bonus": False, "gf": None, "rate": 0.15}], {})
    assert "'=HYPERLINK(1)" in out


def test_private_per_user_and_deletable(w):
    c = w["client"]
    upload(c, "upstox_tradebook.csv")
    assert c.get("/tax", headers=FREE).json()["trades"] == 0                    # someone else sees nothing
    assert db.get_setting("taxlots:u-pro")
    assert c.delete("/tax", headers=PRO).json() == {"deleted": True}
    assert db.get_setting("taxlots:u-pro") is None and c.get("/tax", headers=PRO).json()["trades"] == 0
    assert c.get("/tax").status_code == 401


def test_no_provider_names_or_advice_words(w):
    c = w["client"]
    for p in sorted(FIX.iterdir()):
        upload(c, p.name)
    import json
    text = json.dumps(c.get("/tax", headers=PRO).json()).lower()
    for bad in ("yahoo", "kite", "screener", "finnhub", "you should", "harvest now", "recommend"):
        assert bad not in text, bad


# ---------- web246: the sales' broker, and the year as an Excel file ----------
def test_a_sale_says_its_broker_and_nothing_else_changes():
    from app import tax_brokers, tax_lots
    t = lambda side, d, sym, bk=None: {"side": side, "d": d, "sym": sym, "qty": 1, "price": 10, **({"bk": bk} if bk else {})}
    years = lambda: [{"rows": [{"key": "TCS", "sold": "2025-06-02", "gain": 5}, {"key": "INFY", "sold": "2025-06-02", "gain": 1},
                               {"key": "TCS", "sold": "2025-07-01", "gain": 2}, {"key": "MF:1", "sold": "2025-06-02", "gain": 3, "mf": True}]}]
    rows = lambda y: [r.get("broker") for r in y[0]["rows"]]
    trades = [t("B", "2025-01-01", "TCS", "Zerodha"), t("S", "2025-06-02", "TCS", "Zerodha"), t("S", "2025-06-02", "TCS", "Upstox"), t("S", "2025-07-01", "TCS", "Upstox"),
              t("S", "2025-06-02", "INFY")]
    y = years()
    tax_brokers.name_sales(y, trades, [{"broker": "Zerodha"}, {"broker": "Upstox"}], tax_lots.lot_key)
    assert rows(y) == [tax_brokers.SEVERAL, None, "Upstox", None]           # INFY's trade was saved before brokers were kept, with two in the files
    assert [r["gain"] for r in y[0]["rows"]] == [5, 1, 2, 3]
    y = years()
    tax_brokers.name_sales(y, [t("S", "2025-06-02", "INFY")], [{"broker": "Zerodha"}], tax_lots.lot_key)
    assert rows(y) == [None, "Zerodha", None, None]                         # one broker's files alone: it is theirs
    assert tax_brokers.stamp([{"side": "S"}], "Groww") == [{"side": "S", "bk": "Groww"}] and tax_brokers.stamp([{"side": "S"}], "") == [{"side": "S"}]
    assert [tax_brokers.plain(b) for b in ("Zerodha Console", "Zerodha", "CSV", None)] == ["Zerodha", "Zerodha", "A plain CSV", None]
