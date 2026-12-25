"""Release 225, the taxpayer review's tax findings, with the numbers it was seen with (scratchpad review225/taxpayer/report.md):
a return is never a flat "No" (P0-1); a file is worked out on the salary typed (P0-2); Schedule CG Table F equals Schedule BFLA (P0-3); the Rates
page's own rate is the tax report's (P0-5); a salary with no TDS entered is a question, not a bill with interest (P1-8); a sale with no purchase
is said beside the year's tax (P1-9); the rebate the gains take away is named (P2-12)."""
import base64
from datetime import date, datetime

import pytest

from app import fixed_income as FI, money_advance_tax as A, money_calendar as MC, money_itr as I, money_routes as R, return_duty as D, tax_lots as T, tax_total as TT, tax_tryout
from tests import fx_rates, world

PRO, FREE = world.headers("pro-token"), world.headers("free-token")
OCT28 = date(2026, 10, 28)
# the review's files/meena-tradebook.csv: short-term 45,000 (50,000 + 5,000 − 10,000), long-term 2,10,000, intraday 400 before STT
MEENA = """Date,Symbol,ISIN,Type,Quantity,Price
2025-01-10,TCS,INE467B01029,BUY,200,3000
2026-07-15,TCS,INE467B01029,SELL,200,4000
2026-05-04,INFY,INE009A01021,BUY,100,1400
2026-10-05,INFY,INE009A01021,SELL,100,1900
2026-04-10,HDFCBANK,INE040A01034,BUY,50,1800
2026-09-21,HDFCBANK,INE040A01034,SELL,50,1600
2025-06-10,ITC,INE154A01025,BUY,100,400
2026-06-10,ITC,INE154A01025,SELL,100,450
2025-06-10,SBIN,INE062A01020,BUY,100,700
2026-06-11,SBIN,INE062A01020,SELL,100,800
2026-06-08,INFY,INE009A01021,BUY,20,1500
2026-06-08,INFY,INE009A01021,SELL,20,1520
"""
FNO = {"seg": "fno", "fy": 2026, "first": "2026-06-03", "last": "2026-09-02", "trades": 3, "pnl": -40000.0, "charges": 1262.0, "stt": 999.0, "turnover": 80000.0,
       "turnover_contract": 80000.0, "options": {"pnl": -10000.0, "turnover": 50000.0, "trades": 2}, "futures": {"pnl": -30000.0, "turnover": 30000.0, "trades": 1},
       "by": [], "src": "zerodha"}
LOSS = "Date,Symbol,Type,Quantity,Price\n2025-05-12,TCS,BUY,100,3600\n2025-09-10,TCS,SELL,100,3100\n"                 # files/loss-2526.csv
SELL_ONLY = "Date,Symbol,Type,Quantity,Price\n2026-06-01,TCS,SELL,10,3500\n"                                             # files/sell-only.csv


@pytest.fixture
def w(monkeypatch):
    MC._hits.clear()
    built = world.build(monkeypatch)
    fx_rates.seed()
    for m in (R, FI):
        monkeypatch.setattr(m, "today", lambda: OCT28)
    FI._rates.clear()
    yield built
    from app import money_fx
    money_fx.forget()
    built["close"]()
    MC._hits.clear()
    FI._rates.clear()


def upload(c, csv, h=PRO):
    r = c.post("/tax/import", headers=h, json={"filename": "t.csv", "data": base64.b64encode(csv.encode()).decode(), "mode": "replace"})
    assert r.status_code == 200, r.text
    return r.json()


def income(c, fy, other, h=PRO, **kw):
    r = c.put("/tax/inputs", headers=h, json={"fy": fy, "regime": "new", "other": other, "salary": None, "deductions": 0, "age": "below60", "resident": True, **kw})
    assert r.status_code == 200, r.text


def needed(c, fy=2025):
    return {s["label"]: s["value"] for s in c.get(f"/money/itr?fy={fy}", headers=PRO).json()["summary"]}.get("Return needed")


# ---------- P0-1: whether a return is needed ----------
def test_nothing_entered_says_nothing_about_a_return(w):
    c = w["client"]
    assert needed(c) is None
    # (changed on purpose, Release 236: with nothing entered nothing is worked out at all, so nothing is said to be owed or not owed)
    assert c.get("/money/advance-tax?fy=2025", headers=PRO).json()["payable"] is None


def test_a_loss_and_us_shares_each_need_a_return_whatever_the_income(w):
    c = w["client"]
    upload(c, LOSS)
    said = needed(c)
    assert said.startswith("Yes, to carry the loss forward: the short-term capital loss of ₹50,000") and "sections 80 and 139(3)" in said
    p = c.get("/money/advance-tax?fy=2025", headers=PRO).json()["payable"]
    assert p["return"]["answer"] == "loss" and p["fee_234f"] == 0                    # a reason to file, not a duty: no section 234F fee
    assert c.post("/money/us-tax/trades", headers=PRO, json={"d": "2025-04-15", "side": "B", "sym": "AAPL", "qty": 10, "price": 200, "fees": 0}).status_code == 200
    said = needed(c)
    assert said.startswith("Yes: you held shares outside India") and "₹50,000" in said and "No" not in said.split()
    p = c.get("/money/advance-tax?fy=2025", headers=PRO).json()["payable"]
    assert p["return_needed"] is True and p["past_due"] and p["fee_234f"] == A.FEE_234F_SMALL     # required to file and past 31 July
    # a non-resident has no such duty (the fourth proviso is for residents)
    income(c, 2025, 0, resident=False)
    assert needed(c).startswith("Yes, to carry the loss forward")


def test_the_laws_other_tests():
    d = D.duty
    assert d(2025, 0, 400000)["text"] is None and d(2025, 300000, 400000)["answer"] == "income_only"
    assert "Other tests can still need one" in d(2025, 300000, 400000)["text"] and not d(2025, 300000, 400000)["text"].startswith("No")
    assert d(2025, 400000, 400000)["answer"] == "income_only" and d(2025, 400001, 400000)["answer"] == "yes"
    # rule 12AB: TDS and TCS of ₹25,000 (₹50,000 for a resident of 60 or more), business turnover over ₹60 lakh, from FY 2021-22
    assert d(2025, 1, 400000, credits=24999)["answer"] == "income_only" and d(2025, 1, 400000, credits=25000)["answer"] == "yes"
    assert d(2025, 1, 400000, credits=49999, age="60to79")["answer"] == "income_only" and d(2025, 1, 400000, credits=50000, age="80plus")["answer"] == "yes"
    assert d(2025, 1, 400000, credits=30000, age="60to79", resident=False)["answer"] == "yes"
    assert d(2025, 1, 400000, turnover=6000000)["answer"] == "income_only" and d(2025, 1, 400000, turnover=6000001)["answer"] == "yes"
    assert d(2020, 1, 250000, credits=90000)["answer"] == "income_only"
    # the old regime: the limit is tested before Chapter VI-A deductions (sixth proviso)
    assert d(2025, 200000, 250000, deductions=150000)["answer"] == "yes"


def test_a_year_with_no_return_duty_is_unchanged_when_only_income_is_known():
    s = A.schedule(2024, 0.0, [0.0] * 4, 0.0, [], OCT28)
    p = A.payable(2024, s, 0.0, 120780.0, [], OCT28, exempt=300000.0)
    assert p["return_needed"] is False and p["fee_234f"] == 0 and p["return"]["answer"] == "income_only"


# ---------- P0-3: Schedule CG Table F ----------
def _meena_g(business=True, other=2400000.0, more=()):
    from app import holdings_file as hf
    trades = [*hf.parse_trades(MEENA.encode(), "m.csv")["trades"], *more]
    c = T.compute(trades, today="2026-10-28")
    rows = [r for r in c["realised"] if r["fy"] == 2026]
    y = T.with_total(T.year(2026, c["realised"], c["intraday"], limit=None), [FNO] if business else [], {"other": other, "salary": other})
    return {"fy": 2026, "y": y, "rows": rows, "names": c["names"], "made": datetime(2026, 10, 28)}


def test_table_f_equals_schedule_bfla():
    g = _meena_g()
    f = {r[0]: r for r in I.t_cg_periods(g)["rows"]}
    cyla = {r[2]: r[3] for r in I.t_setoff(g)["rows"]}
    used = cyla["Short-term capital gains at 20%"]
    assert used == pytest.approx(40870, abs=2)                                       # the F&O loss of 41,262 less the intraday profit
    assert f["111A at 20%"][6] == pytest.approx(45000 - used, abs=0.01) and f["111A at 20%"][6] == pytest.approx(4130, abs=2)
    assert f["112A at 12.5%"][6] == 210000                                           # before the ₹1.25 lakh exemption (it was 85,000)
    for r in f.values():
        assert sum(r[1:6]) == pytest.approx(r[6], abs=0.02) and min(r[1:6]) >= 0


def test_table_f_and_the_two_schedules_agree_with_and_without_a_loss():
    for business in (True, False):
        g = _meena_g(business)
        after = {b["key"]: b["after_setoff"] for b in g["y"]["buckets"]}
        cyla = sum(r[3] for r in I.t_setoff(g)["rows"] if "capital gains" in r[2])
        total = sum(r[6] for r in I.t_cg_periods(g)["rows"])
        assert total == pytest.approx(sum(after.values()) - cyla, abs=0.05)
    # a loss past every other head reaches the long-term gains too, the exempt part last
    g = _meena_g()
    g["y"] = T.with_total(g["y"], [{**FNO, "pnl": -200000.0, "charges": 0.0}], {"other": 2400000.0, "salary": 2400000.0})
    f = {r[0]: r[6] for r in I.t_cg_periods(g)["rows"]}
    assert f["111A at 20%"] == 0 and f["112A at 12.5%"] == pytest.approx(210000 + 45000 + g["y"]["intraday"]["pnl"] - 200000, abs=0.05)


def test_table_f_has_one_row_a_rate():
    row = {"bought": "2023-01-02", "sold": "2026-05-04", "fy": 2026, "qty": 1.0, "cost": 0.0, "sale": 1000.0, "gain": 1000.0, "key": "X", "bucket": "lt_112", "term": "LT",
           "gf": None, "rate": 0.125}
    g = _meena_g(False)
    g["unit_rows"] = [row]
    g["y"] = {**g["y"], "buckets": [*g["y"]["buckets"], {"key": "lt_112", "after_setoff": 1000.0, "exempt": 0.0}], "total": {}}
    f = {r[0]: r[6] for r in I.t_cg_periods(g)["rows"]}
    assert f["112A and 112 at 12.5%"] == 211000


# ---------- P0-2: a file on top of the salary typed ----------
def _try(w, csv, q=""):
    return w["client"].post(f"/public/tax-tryout?filename=t.csv{q}", content=csv.encode(), headers={"Content-Type": "application/octet-stream", "X-Forwarded-For": "203.0.113.99"})


def test_a_file_is_worked_out_on_the_salary_typed(w, monkeypatch):
    monkeypatch.setattr(tax_tryout, "_today", lambda: OCT28)
    alone = _try(w, MEENA).json()
    assert alone["advance"]["due"] is False and "no salary or other income" in alone["notes"][0] and alone["other"] == 0
    d = _try(w, MEENA, "&other=2500000").json()
    a = d["advance"]
    # the review's working: (45,000 × 20% + 85,000 × 12.5% + 392 × 30%) × 1.04 = ₹20,532; 75% of it by 15 December
    assert a["due"] is True and a["net"] == pytest.approx(20532, abs=15) and a["by_dec"]["required"] == pytest.approx(15399, abs=12)
    assert d["other"] == 2500000 and "salary and other income you typed" in d["notes"][0]
    less = _try(w, MEENA, "&other=2500000&tds=5000").json()["advance"]
    assert less["net"] == pytest.approx(a["net"] - 5000, abs=0.01)
    # one way for a file and typed figures: the same gains typed give the same answer
    t = tax_tryout.typed(45000, 210000, d["year"]["intraday"]["pnl"], 0, today=OCT28, other=2500000)["advance"]
    assert t["net"] == pytest.approx(a["net"], abs=11)
    assert _try(w, MEENA, "&other=-1").status_code == 400


def test_the_rebate_the_gains_take_away_is_named():
    d = tax_tryout.typed(200000, 0, 0, 0, today=OCT28, other=1275000)
    assert d["advance"]["net"] == pytest.approx(104000, abs=1)
    assert d["rebate_ended"] == {"lost": 60000.0, "left": 0, "limit": 1200000, "income": 1400000.0}
    assert tax_tryout.typed(200000, 0, 0, 0, today=OCT28, other=1000000)["rebate_ended"] is None      # total income 11,25,000: the rebate stands
    assert tax_tryout.typed(200000, 0, 0, 0, today=OCT28, other=2500000)["rebate_ended"] is None      # no rebate to lose


# ---------- P0-5: the Rates page's own rate ----------
def test_the_rates_page_uses_the_tax_reports_marginal_rate(w):
    c = w["client"]
    upload(c, MEENA)
    T.save("u-pro", T.load("u-pro")["trades"], T.load("u-pro")["files"], {}, [FNO])
    income(c, 2026, 2400000)
    d = c.get("/money/rates", headers=PRO).json()
    assert d["basis"] == "estimate" and d["tax_rate"] == pytest.approx(20.8, abs=0.01) and d["mine"]["from_report"] and d["mine"]["fy"] == 2026
    # the site's own report, with ₹10,000 of interest more, says the same
    def total(other):
        income(c, 2026, other, salary=2400000)
        return next(y for y in c.get("/tax", headers=PRO).json()["years"] if y["fy"] == 2026)["total"]["total"]
    assert (total(2410000) - total(2400000)) / 100 == pytest.approx(d["tax_rate"], abs=0.01)
    # a saved change is counted at once, not after the few minutes the rate is kept
    income(c, 2026, 100000)
    assert c.get("/money/rates", headers=PRO).json()["tax_rate"] == 0                # within the basic exemption, truly 0%


def test_the_rate_without_files_is_the_typed_income_alone_as_before(w):
    c = w["client"]
    income(c, 2026, 3000000)
    d = c.get("/money/rates", headers=PRO).json()
    assert d["tax_rate"] == pytest.approx(31.2, abs=0.01) and not d["mine"].get("from_report")


# ---------- P1-8: a salary with no TDS entered ----------
def test_a_salary_with_no_tds_is_a_question_with_no_interest(w):
    c = w["client"]
    upload(c, MEENA)
    income(c, 2026, 2400000)
    a = c.get("/money/advance-tax?fy=2026", headers=PRO).json()
    ask = a["tds_ask"]
    alone = TT.estimate(2026, {"other": 2400000, "salary": 2400000}, [], 0, 0)["rounded"]["tax"]
    assert ask == {"salary": 2400000.0, "tax": alone} and alone > 250000
    s = a["schedule"]
    assert s["interest_held"] and s["interest_234c"] == 0 and a["standing"]["interest"] == 0 and "no TDS" in s["steps"][0]
    evs = [e for e in c.get("/money/calendar?start=2026-12-01&end=2026-12-31", headers=PRO).json()["events"] if e["date"] == "2026-12-15" and e["cat"] == "tax"]
    assert len(evs) == 1 and "TDS on your salary isn't entered" in evs[0]["title"] and not evs[0].get("amount")
    # one press: the employer cut the tax on the salary. What is left is what the trades add, as the signed-out page says
    got = c.put("/money/advance-tax", headers=PRO, json={"fy": 2026, "tds": 0, "paid": [], "lines": [{"kind": "TDS", "section": "192", "who": "Employer", "amount": ask["tax"]}]}).json()
    assert got["tds_ask"] is None and got["schedule"]["net"] == pytest.approx(got["schedule"]["tax"] - alone, abs=0.01) and got["schedule"]["net"] < 25000
    # or none was cut: the figures and the interest stand, and a later save keeps the answer
    got = c.put("/money/advance-tax", headers=PRO, json={"fy": 2026, "tds": 0, "paid": [], "lines": [], "tds_none": True}).json()
    assert got["tds_ask"] is None and got["schedule"]["interest_234c"] > 0
    got = c.put("/money/advance-tax", headers=PRO, json={"fy": 2026, "tds": 0, "paid": [{"d": "2026-06-10", "amount": 100}], "lines": []}).json()
    assert got["tds_ask"] is None and got["inputs"]["tds_none"] is True


def test_no_question_without_a_salary_or_without_tax_on_it():
    def t(other, salary):
        return TT.estimate(2026, {"other": other, "salary": salary}, [], 0.0, 0.0)
    assert A.tds_question(2026, t(2400000, 0), 0.0, {}) is None                       # none of it salary
    assert A.tds_question(2026, t(1000000, 1000000), 0.0, {}) is None                 # the rebate covers it: no TDS to cut
    assert A.tds_question(2026, t(2400000, 2400000), 1.0, {}) is None
    assert A.tds_question(2026, t(2400000, 2400000), 0.0, {"tds_none": True}) is None
    assert "tds_none" not in A.clean_year({"tds": 5, "tds_none": True}) and "tds_none" not in A.clean_year({})


# ---------- P1-9: a sale with no purchase ----------
def test_a_sale_with_no_purchase_is_in_its_year_and_counted_out_loud(w, monkeypatch):
    c = w["client"]
    rep = upload(c, SELL_ONLY)["report"]
    y = next(x for x in rep["years"] if x["fy"] == 2026)
    assert rep["not_counted"] == 1 and y["not_counted"] == {"sales": 1, "keys": ["TCS"]}
    assert next(x for x in rep["years"] if x["fy"] == 2025)["not_counted"] is None
    monkeypatch.setattr(tax_tryout, "_today", lambda: OCT28)
    assert _try(w, SELL_ONLY).json()["unmatched"]["lines"] == 1
