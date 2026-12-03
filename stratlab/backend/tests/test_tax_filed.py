"""tax106: taxes paid per year (TDS and TCS lines, advance and self-assessment tax), "still to pay" or "refund due",
sections 234B and 234C from the actual dates, and last year's filed return (its Schedule CFL losses and taxes paid), the
AIS and Form 26AS read for the tax report.

The ITR, AIS and Form 26AS files in tests/fixtures/tax106 are SYNTHETIC: made-up people and figures, shaped after the
published schemas' field names (see the README there)."""
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import time_machine

from app import money_advance_tax as A, tax_export, tax_filed as F, tax_lots as T
from tests import world

PRO, FREE = world.headers("pro-token"), world.headers("free-token")
FIX = Path(__file__).parent / "fixtures" / "tax106"


def raw(name: str) -> bytes:
    return (FIX / name).read_bytes()


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


@pytest.fixture
def paid(monkeypatch):
    """Plans enforced (payments live), so Free sees the locked parts."""
    from app.config import settings
    for k, v in (("RAZORPAY_KEY_ID", "rzp_live_x"), ("RAZORPAY_KEY_SECRET", "s"), ("RAZORPAY_PLAN_BASIC", "b"), ("RAZORPAY_PLAN_PRO", "p")):
        monkeypatch.setattr(settings, k, v)
    from app import plans, auth
    monkeypatch.setattr(plans, "access_plan", lambda p: p.get("plan") or "free")
    monkeypatch.setattr(auth, "access_plan", lambda p: p.get("plan") or "free")


# ---------- sections 234B and 234C, worked by hand ----------
def pays(*rows):
    return [{"d": d, "amount": a, **({"kind": k[0]} if k else {})} for d, a, *k in rows]


def test_234c_and_234b_worked_example():
    # FY 2025-26, tax less TDS ₹2,00,000. Paid 20,000 (15 Jun), 40,000 (15 Sep), 60,000 (15 Dec), 40,000 (15 Mar).
    # 234C, 1% a month on each shortfall (3 months, March 1):
    #   June:  15% = 30,000, paid 20,000 = 10% (< 12%, so no relief): short 10,000 x 3% =   300
    #   Sept:  45% = 90,000, paid 60,000 = 30% (< 36%):                short 30,000 x 3% =   900
    #   Dec:   75% = 1,50,000, paid 1,20,000:                          short 30,000 x 3% =   900
    #   March: 100% = 2,00,000, paid 1,60,000:                         short 40,000 x 1% =   400   -> 2,500
    # 234B: paid by 31 March 1,60,000 < 90% (1,80,000); shortfall 40,000, paid as self-assessment tax on 10 Jul 2026:
    #   April, May, June, July = 4 months x 1% x 40,000 = 1,600
    s = A.schedule(2025, 200000.0, [200000.0] * 4, 0.0,
                   pays(("2025-06-15", 20000.0), ("2025-09-15", 40000.0), ("2025-12-15", 60000.0), ("2026-03-15", 40000.0),
                        ("2026-07-10", 40000.0, "self")), date(2026, 12, 2))
    assert [r["interest_234c"] for r in s["instalments"]] == [300, 900, 900, 400] and s["interest_234c"] == 2500
    b = s["b234"]
    assert b["applies"] and b["short"] == 40000 and b["months"] == 4 and b["interest"] == 1600 and b["fully_paid"]


def test_234b_runs_on_what_is_left_after_each_self_assessment_payment_and_234a_after_the_due_date():
    # FY 2025-26, tax ₹1,00,000, advance tax 50,000 on 14 Mar 2026 (50%: under 90%, so 234B applies on 50,000).
    # Self-assessment 20,000 on 25 May 2026 (month 2) and 30,000 on 20 Aug 2026 (month 5).
    #   234B: Apr 50,000 x 1% = 500; May 500 (paid in May: interest for May on the amount before it), then 30,000:
    #         Jun 300, Jul 300, Aug 300 -> 1,900 over 5 months.
    #   234C: Jun 15,000 x 3% = 450; Sep 45,000 x 3% = 1,350; Dec 75,000 x 3% = 2,250; Mar 50,000 x 1% = 500 -> 4,550.
    #   234A: due 31 Jul 2026 (no business income); unpaid then 1,00,000 - 50,000 - 20,000 = 30,000, paid 20 Aug (1 month
    #         late): 30,000 x 1% = 300; filed "today" (2 Dec 2026), after the due date, so the 234F fee: 5,000 (income > 5 lakh).
    #   Payable: 0 tax left + 300 + 1,900 + 4,550 + 5,000 = 11,750.
    today = date(2026, 12, 2)
    p = pays(("2026-03-14", 50000.0, "advance"), ("2026-05-25", 20000.0, "self"), ("2026-08-20", 30000.0, "self"))
    s = A.schedule(2025, 100000.0, [100000.0] * 4, 0.0, p, today)
    assert s["b234"]["interest"] == 1900 and s["b234"]["months"] == 5
    assert [x["base"] for x in s["b234"]["periods"]] == [50000, 30000] and [x["months"] for x in s["b234"]["periods"]] == [2, 3]
    assert s["interest_234c"] == 4550
    pay = A.payable(2025, s, 100000.0, 1000000.0, p, today)
    assert pay["interest_234a"] == 300 and pay["fee_234f"] == 5000 and pay["total"] == 11750
    st = A.standing(2025, s, 100000.0, p, today, pay)
    assert st["status"] == "to_pay" and st["amount"] == 11750 and st["left"] == 0 and st["interest"] == 6750
    assert any("Still to pay: ₹11,750" in x for x in st["steps"])


def test_self_assessment_tax_before_1_april_stops_234b_before_it_starts():
    # Tax ₹1,00,000, no advance tax; ₹1,00,000 paid as self-assessment tax on 20 Mar 2026. It isn't advance tax, so 234C
    # stays (450 + 1,350 + 2,250 + 1,000 = 5,050), but the shortfall is paid before 1 April: no 234B (section 234B(2)).
    s = A.schedule(2025, 100000.0, [100000.0] * 4, 0.0, pays(("2026-03-20", 100000.0, "self")), date(2026, 6, 1))
    assert s["paid"] == 0 and s["interest_234c"] == 5050
    assert s["b234"]["applies"] and s["b234"]["interest"] == 0 and s["b234"]["months"] == 0


def test_advance_tax_dated_after_31_march_counts_as_self_assessment():
    p = pays(("2026-04-05", 10000.0, "advance"))
    adv, later = A.split_paid(2025, p)
    assert adv == [] and later == p
    s = A.schedule(2025, 100000.0, [100000.0] * 4, 0.0, p, date(2026, 5, 1))
    assert any("counts as self-assessment tax" in x for x in s["steps"])


def test_tcs_comes_off_like_tds_and_a_refund_is_said_as_one():
    # Tax ₹50,000; TDS 40,000 and TCS 15,000: 55,000 paid, 5,000 more than the tax: no advance tax due, refund 5,000
    v = A.clean_year({"lines": [{"kind": "TDS", "section": "195", "who": "Broker", "amount": 40000},
                                {"kind": "TCS", "section": "206CQ", "who": "Bank", "amount": 15000}]})
    tds, tcs = A.credits(v)
    assert (tds, tcs) == (40000, 15000)
    s = A.schedule(2025, 50000.0, [50000.0] * 4, tds, [], date(2026, 12, 2), tcs=tcs)
    assert not s["due"] and s["net"] == 0 and "less TDS and TCS" in s["steps"][0]
    # worked out in May 2026, before the return's due date: no late fee comes off the refund
    pay = A.payable(2025, s, 50000.0, 400000.0, [], date(2026, 5, 1))
    assert ("Less TCS", -15000) in [(x["label"], x["amount"]) for x in pay["lines"]] and pay["refund"] == 5000
    st = A.standing(2025, s, 50000.0, [], date(2026, 5, 1), pay)
    assert st["status"] == "refund" and st["amount"] == 5000 and any(x.startswith("Refund due: ₹5,000") for x in st["steps"])


def test_the_running_year_shows_still_to_pay_with_only_234c_so_far():
    # FY 2026-27 on 2 Dec 2026: tax 1,00,000, paid 15,000 on 15 Jun and 30,000 on 15 Sep: on time, no interest yet.
    p = pays(("2026-06-15", 15000.0), ("2026-09-15", 30000.0))
    s = A.schedule(2026, 100000.0, [100000.0] * 4, 0.0, p, date(2026, 12, 2))
    st = A.standing(2026, s, 100000.0, p, date(2026, 12, 2))
    assert st["running"] and st["status"] == "to_pay" and st["amount"] == 55000 and st["interest"] == 0
    assert "still running" in st["steps"][0]


def test_stored_lines_and_payments_are_checked():
    v = A.clean_year({"tds": 100, "lines": [{"kind": "tcs", "section": " 206c(1h) ", "who": "A\x00B", "tan": "pnea00000d", "amount": 50, "src": "26as"},
                                            {"kind": "TDS", "amount": -3}, {"kind": "TDS", "amount": float("nan")}, "junk",
                                            {"kind": "X", "section": "194A", "amount": 7, "src": "evil"}],
                      "paid": [{"d": "2026-01-02", "amount": 5, "kind": "self", "bsr": "05-10308", "challan": "00412x", "src": "ais"},
                               {"d": "2026-01-03", "amount": 6, "kind": "bogus"}]})
    assert v["lines"] == [{"kind": "TCS", "section": "206C(1H)", "who": "A B", "amount": 50.0, "tan": "PNEA00000D", "src": "26as"},
                          {"kind": "TDS", "section": "194A", "who": "", "amount": 7.0}]
    assert v["paid"] == [{"d": "2026-01-02", "amount": 5.0, "kind": "self", "bsr": "0510308", "challan": "00412", "src": "ais"},
                         {"d": "2026-01-03", "amount": 6.0}]
    assert A.credits(v) == (107.0, 50.0)          # the one TDS figure of before, added to the lines


# ---------- the filed return ----------
def test_itr2_schedule_cfl_set_off_shared_oldest_first_with_expiry():
    r = F.read_itr(raw("itr2_ay2025.json"))
    assert (r["form"], r["ay"], r["fy"]) == ("ITR-2", 2025, 2024) and r["label"] == "FY 2024-25 (AY 2025-26)"
    assert r["filed_on"] == "2025-07-20" and r["due"] == "2025-09-15" and not r["late"] and r["section"].startswith("139(1)")
    got = {(x["fy"], x["kind"]): (x["brought"], x["used"], x["left"], x["keep"], x["expired"]) for x in r["losses"]}
    # 5,000 of short-term loss set off this year: 3,000 from FY 2016-17 (its last year), then 2,000 from FY 2018-19
    assert got[(2016, "st")] == (3000, 3000, 0, 0, True)
    assert got[(2018, "st")] == (10000, 2000, 8000, 8000, False)
    assert got[(2023, "st")] == (40000, 0, 40000, 40000, False)
    # 5,000 of long-term loss: 4,000 from FY 2018-19, 1,000 from FY 2022-23
    assert got[(2018, "lt")][2] == 0 and got[(2022, "lt")] == (6000, 1000, 5000, 5000, False)
    assert got[(2022, "house")][3] == 12000                        # kept, outside the report's scope
    cur = next(x for x in r["losses"] if x["current"])
    assert (cur["fy"], cur["kind"], cur["keep"], cur["until_fy"]) == (2024, "st", 20000, 2032)
    assert r["notes"] == []                                        # the rows add up to the return's own totals
    t = r["taxes"]
    assert [(p["d"], p["amount"], p["kind"], p["bsr"], p["challan"]) for p in t["paid"]] == [
        ("2024-09-14", 15000, "advance", "0510308", "11201"), ("2025-03-15", 25000, "advance", "0510308", "11877"),
        ("2025-07-18", 4200, "self", "6390340", "20311")]
    assert sorted((x["kind"], x["section"], x["tan"], x["amount"]) for x in t["lines"]) == [
        ("TCS", "206C", "PNEA00000D", 9000), ("TDS", "192", "DELA00000A", 60000), ("TDS", "194", "BLRA00000C", 700),
        ("TDS", "194A", "MUMA00000B", 1500)]
    assert t["totals"] == {"advance": 40000, "tds": 62200, "tcs": 9000, "self": 4200, "total": 115400}


def test_itr3_belated_return_leaves_its_own_year_losses_out_but_not_house_property():
    r = F.read_itr(raw("itr3_ay2026_belated.json"))
    assert r["form"] == "ITR-3" and r["late"] and r["section"] == "139(4), belated"
    assert r["due"] == "2026-08-31"                               # business income from FY 2025-26: 31 August (Finance Act 2026)
    cur = {x["kind"]: x for x in r["losses"] if x["current"]}
    assert not cur["st"]["allowed"] and cur["st"]["keep"] == 0 and not cur["speculative"]["allowed"]
    assert cur["house"]["allowed"] and cur["house"]["keep"] == 30000
    old = {(x["fy"], x["kind"]): x for x in r["losses"] if not x["current"]}
    assert old[(2020, "speculative")]["expired"]                    # 4 years: FY 2020-21's last year was FY 2024-25
    assert old[(2022, "business")]["keep"] == 100000 and old[(2022, "speculative")]["keep"] == 2500
    assert "section 80" in r["notes"][0]
    assert r["taxes"]["paid"] == [{"d": "2026-10-10", "amount": 12000.0, "kind": "self", "bsr": "0004329", "challan": "501"}]
    assert r["taxes"]["lines"][0]["section"] == "195"


def test_an_older_schema_and_a_return_late_by_its_dates():
    r = F.read_itr(raw("itr2_ay2019_old.json"))
    assert r["ay"] == 2019 and not r["late"]                       # filed under 139(1): the portal took it in time
    assert r["taxes"]["paid"][0]["kind"] == "advance" and r["taxes"]["lines"][0]["amount"] == 1200
    doc = json.loads(raw("itr2_ay2019_old.json"))
    del doc["ITR2"]["PartA_GEN1"]
    r = F.read_itr(json.dumps(doc).encode())
    assert r["late"] and "after its due date" in r["late_reason"] and r["filed_on"] == "2019-08-20"
    assert next(x for x in r["losses"] if x["current"])["keep"] == 0


@pytest.mark.parametrize("data,code", [(b"", "empty"), (b"%PDF-1.7 ...", "pdf"), (b"PK\x03\x04zip", "zip"), (b"name,qty\nINFY,1", "not_json"),
                                       (raw("not_a_return.json"), "not_itr"), (b'{"ITR": {"ITR2": {"ScheduleCFL": {}}}}', "no_year"),
                                       (b"{" + b" " * (5 * 1024 * 1024) + b"}", "too_big")])
def test_files_that_arent_a_return_get_a_clear_message(data, code):
    with pytest.raises(F.FiledError) as e:
        F.read_itr(data)
    assert e.value.code == code and e.value.message


# ---------- AIS and Form 26AS ----------
def test_ais_tds_tcs_and_tax_payments_bottom_entries_only():
    r = F.read_statement(raw("ais_fy2025.json"), "ais.json")
    assert r["source"] == "ais" and r["fy"] == 2025
    assert sorted((x["kind"], x["section"], x["amount"]) for x in r["lines"]) == [("TCS", "206CQ", 40000), ("TDS", "194A", 2500), ("TDS", "195", 18720)]
    assert [(p["d"], p["kind"], p["amount"]) for p in r["paid"]] == [("2025-09-14", "advance", 30000), ("2026-03-13", "advance", 45000),
                                                                      ("2026-07-20", "self", 5500)]
    assert "1 payment entry" in r["notes"][0]                      # the one with no date or amount: counted, not guessed


def test_an_ais_with_nothing_readable_says_so():
    with pytest.raises(F.FiledError) as e:
        F.read_statement(b'{"financialYear": "2025-26", "rows": [{"amount": 5000, "desc": "something"}]}', "x.json")
    assert e.value.code == "nothing_read" and "by hand" in e.value.message


def test_form_26as_text_old_and_new_layouts():
    r = F.read_statement(raw("form26as_fy2023_old.txt"), "26as.txt")
    assert r["fy"] == 2023
    assert sorted((x["kind"], x["section"], x["amount"]) for x in r["lines"]) == [("TCS", "206CL", 9000), ("TDS", "194", 1000), ("TDS", "194A", 3000)]
    assert [(p["kind"], p["amount"], p["challan"]) for p in r["paid"]] == [("advance", 20000, "00412"), ("self", 3500, "00977")]
    notes = " ".join(r["notes"])
    assert "status U" in notes and "minor head 400" in notes and "Part A2" in notes
    r = F.read_statement(raw("form26as_fy2025_new.txt"), "26as.txt")
    assert r["fy"] == 2025 and r["lines"] == [{"kind": "TDS", "section": "195", "who": "EXAMPLE BROKING PVT LTD", "tan": "BLRA00000C",
                                               "amount": 18720.0, "entries": 1}]
    assert any("AIS" in n for n in r["notes"]) and "Part IV" in " ".join(r["notes"])
    for data, code in ((b"PK\x03\x04", "zip"), (b"just some text\nwith lines", "not_26as")):
        with pytest.raises(F.FiledError) as e:
            F.read_statement(data, "x.txt")
        assert e.value.code == code


# ---------- the losses in the report ----------
def _years(trades, filed, fys=(2024, 2025)):
    c = T.compute(trades, today="2026-12-02")
    eq, units = T.split_units(c)
    return T.years_with_total(list(fys), eq, c["intraday"], [], units, c["names"], [], {}, {}, limit=0, filed=filed)


def b(d, qty, price, key="A"):
    return {"d": d, "side": "B", "qty": qty, "price": price, "sym": key}


def s(d, qty, price, key="A"):
    return {"d": d, "side": "S", "qty": qty, "price": price, "sym": key}


def test_a_filed_returns_losses_replace_the_files_own_without_double_counting():
    # files: a short-term loss of 30,000 in FY 2024-25, and a short-term gain of 50,000 in FY 2025-26
    trades = [b("2024-05-02", 10, 5000), s("2024-08-01", 10, 2000), b("2025-05-02", 10, 1000, "B"), s("2025-08-01", 10, 6000, "B")]
    plain = _years(trades, None)
    assert [(p["fy"], p["used"]) for p in plain[2025]["brought_forward"]] == [(2024, 30000)]
    # the filed return for FY 2024-25 says 20,000 (FY 2023-24) and 25,000 (FY 2024-25) short-term carry forward
    filed = {2024: [{"fy": 2023, "kind": "st", "amt": 20000.0}, {"fy": 2024, "kind": "st", "amt": 25000.0}]}
    y = _years(trades, filed)[2025]
    assert [(p["fy"], p["used"], p.get("filed")) for p in y["brought_forward"]] == [(2023, 20000, 2024), (2024, 25000, 2024)]
    assert sum(p["used"] for p in y["brought_forward"]) == 45000          # not 30,000 + 45,000
    assert y["filed_return"] == {"fy": 2024, "label": "FY 2024-25", "applied_here": True}
    assert any("from your filed return for FY 2024-25" in x for x in y["steps"])
    # the year of the return itself still comes from the files
    assert _years(trades, filed)[2024]["carry_forward"]["st"] == 30000


def test_an_older_return_carries_through_years_without_trades_and_expires():
    filed = {2016: [{"fy": 2016, "kind": "st", "amt": 9000.0}], }
    trades = [b("2024-05-02", 10, 100), s("2024-08-01", 10, 1100)]            # 10,000 short-term gain in FY 2024-25
    y = _years(trades, filed, fys=(2024,))[2024]
    assert y["brought_forward"][0]["used"] == 9000                          # FY 2016-17 + 8 = FY 2024-25: its last year
    y = _years([b("2025-05-02", 10, 100), s("2025-08-01", 10, 1100)], filed, fys=(2025,))[2025]
    assert y["brought_forward"] == []                                       # expired after FY 2024-25


def test_business_losses_from_a_return_reach_the_total_estimate():
    filed = {2024: [{"fy": 2022, "kind": "business", "amt": 100000.0}]}
    c = T.compute([], today="2026-12-02")
    biz = [{"seg": "fno", "fy": 2025, "first": "2025-05-01", "last": "2026-03-01", "pnl": 300000.0, "turnover": 900000.0,
            "turnover_contract": 400000.0, "charges": 0.0, "stt": 0.0, "trades": 10}]
    y = T.years_with_total([2025], [], c["intraday"], [], [], {}, biz, {}, {}, limit=0, filed=filed)[2025]
    bf = y["total"]["brought_forward"]
    assert bf[0]["used"] == 100000 and bf[0]["filed"] == 2024
    assert any("from your filed return for FY 2024-25" in x for x in y["total"]["steps"])


def test_a_confirmed_return_is_cleaned_before_it_is_kept():
    r = F.clean_return({"fy": 2024, "losses": [{"fy": 2016, "kind": "st", "amt": 5}, {"fy": 2020, "kind": "speculative", "amt": 5},
                                                {"fy": 2021, "kind": "speculative", "amt": 5}, {"fy": 2023, "kind": "lt", "amt": -1},
                                                {"fy": 2025, "kind": "st", "amt": 1}, {"fy": 2022, "kind": "nope", "amt": 1}]})
    # FY 2016-17's 8 years and FY 2020-21's 4 years end with FY 2024-25: nothing to carry; a year after the return isn't one
    assert r["losses"] == [{"fy": 2021, "kind": "speculative", "amt": 5.0}]


# ---------- through the API ----------
@time_machine.travel(datetime(2026, 12, 2, 6, 0, tzinfo=ZoneInfo("UTC")))
def test_upload_reads_without_saving_then_confirm_changes_the_set_off(w):
    c = w["client"]
    uid = "u-pro"
    T.save(uid, [b("2025-05-02", 10, 1000), s("2025-08-01", 10, 9000)], [], {}, [])       # 80,000 short-term gain in FY 2025-26
    before = next(y for y in c.get("/tax", headers=PRO).json()["years"] if y["fy"] == 2025)
    assert before["brought_forward"] == []
    r = c.post("/tax/filed/read", headers={**PRO, "content-type": "application/octet-stream"}, content=raw("itr2_ay2025.json"))
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["fy"] == 2024 and got["can_save_paid"] and len(got["losses"]) == 7
    assert F.load(uid)["returns"] == {}                                     # read, not kept
    keep = [{"fy": x["fy"], "kind": x["kind"], "amt": x["keep"]} for x in got["losses"] if x["keep"] > 0]
    r = c.put("/tax/filed", headers=PRO, json={"fy": 2024, "form": "ITR-2", "filed_on": got["filed_on"], "due": got["due"], "src": "itr", "losses": keep})
    assert r.status_code == 200, r.text
    assert [(x["kind"], x["amt"]) for x in r.json()["returns"][0]["losses"]] == [("st", 8000), ("house", 12000), ("lt", 5000), ("st", 40000), ("st", 20000)]
    rep = c.get("/tax", headers=PRO).json()
    y = next(y for y in rep["years"] if y["fy"] == 2025)
    assert [(p["fy"], p["kind"], p["used"]) for p in y["brought_forward"]] == [(2018, "st", 8000), (2022, "lt", 0), (2023, "st", 40000), (2024, "st", 20000)]
    assert rep["filed"]["returns"][0]["fy"] == 2024
    # the export keeps the confirmed losses, and "delete my tax data" removes them
    assert c.get("/me/export", headers=PRO).json()["filed_returns"]["returns"]["2024"]["losses"]
    assert c.delete("/tax/filed?fy=2024", headers=PRO).json()["returns"] == []
    c.put("/tax/filed", headers=PRO, json={"fy": 2024, "losses": keep})
    assert c.delete("/tax", headers=PRO).status_code == 200 and F.load(uid)["returns"] == {}


def test_upload_limits_and_bad_files_over_the_api(w):
    c = w["client"]
    h = {**PRO, "content-type": "application/octet-stream"}
    r = c.post("/tax/filed/read", headers=h, content=b"x" * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413
    r = c.post("/tax/filed/read", headers=h, content=raw("not_a_return.json"))
    assert r.status_code == 400 and r.json()["detail"]["code"] == "not_itr" and "isn't an income tax return" in r.json()["detail"]["message"]
    r = c.put("/tax/filed", headers=PRO, json={"fy": 2024, "losses": [{"fy": 2025, "kind": "st", "amt": 1}]})
    assert r.status_code == 400


@time_machine.travel(datetime(2026, 12, 2, 6, 0, tzinfo=ZoneInfo("UTC")))
def test_taxes_paid_change_still_to_pay_and_the_statement_read_is_pro(w, paid):
    c = w["client"]
    assert c.put("/tax/inputs", headers=PRO, json={"fy": 2025, "regime": "new", "other": 2000000, "salary": 2000000, "deductions": 0}).status_code == 200
    a = c.get("/money/advance-tax?fy=2025", headers=PRO).json()
    st0 = a["standing"]
    assert st0["status"] == "to_pay" and st0["paid"] == 0
    tax = a["schedule"]["tax"]
    body = {"fy": 2025, "tds": 0, "lines": [{"kind": "TDS", "section": "192", "who": "Employer", "amount": 100000},
                                            {"kind": "TCS", "section": "206CQ", "who": "Bank", "amount": 10000, "src": "26as"}],
            "paid": [{"d": "2025-09-15", "amount": 50000, "kind": "advance", "bsr": "0510308", "challan": "1"},
                     {"d": "2026-07-01", "amount": 20000, "kind": "self"}]}
    r = c.put("/money/advance-tax", headers=PRO, json=body)
    assert r.status_code == 200, r.text
    st = r.json()["standing"]
    assert st["tds"] == 100000 and st["tcs"] == 10000 and st["advance"] == 50000 and st["self_assessment"] == 20000
    assert st["left"] == round(tax - 180000, 2) and st["net"] < st0["net"]
    assert r.json()["inputs"]["lines"][1]["src"] == "26as"
    # saving without `lines` keeps the saved ones (an older page sends tds and paid only)
    r = c.put("/money/advance-tax", headers=PRO, json={"fy": 2025, "tds": 0, "paid": []})
    assert len(r.json()["inputs"]["lines"]) == 2
    # the ITR export's summary and the tax report's CSV show the taxes paid
    csv = c.get("/tax/export?fy=2025&format=csv", headers=PRO).text
    assert "Taxes paid" in csv and "TCS," in csv and ("Still to pay (estimate)" in csv or "Refund due (estimate)" in csv)
    pv = {x["label"]: x["value"] for x in c.get("/money/itr?fy=2025", headers=PRO).json()["summary"]}
    assert pv["TCS entered"] == "₹10,000" and pv["TDS entered"] == "₹1,00,000"
    assert "Still to pay (estimate)" in pv or "Refund due (estimate)" in pv
    # reading an AIS is Pro, and saves nothing
    h = {**PRO, "content-type": "application/octet-stream"}
    r = c.post("/money/tax-paid/read?filename=ais.json", headers=h, content=raw("ais_fy2025.json"))
    assert r.status_code == 200 and r.json()["fy"] == 2025 and len(r.json()["lines"]) == 3
    assert len(A.load("u-pro")["years"][2025]["lines"]) == 2
    assert c.post("/money/tax-paid/read?filename=ais.json", headers={**FREE, "content-type": "application/octet-stream"},
                  content=raw("ais_fy2025.json")).status_code == 402
    assert c.get("/me/export", headers=PRO).json()["taxes_paid"]["years"]["2025"]["lines"]


def test_the_csv_summary_names_losses_used_and_says_when_no_taxes_paid_were_entered():
    trades = [b("2025-05-02", 10, 1000), s("2025-08-01", 10, 9000)]
    y = _years(trades, {2024: [{"fy": 2023, "kind": "st", "amt": 20000.0}]}, fys=(2025,))[2025]
    text = tax_export.to_csv(y, y["rows"], {})
    assert "Short-term capital loss brought forward and set off (from your filed return for FY 2024-25),\"₹20,000\"" in text
    assert "None entered" in text
    pdf = tax_export.to_pdf(y, {}, None, {"tds": 1000.0, "tcs": 0.0, "advance": 0.0, "self_assessment": 0.0, "paid": 1000.0,
                                           "interest": 0.0, "fee": 0.0, "status": "to_pay", "amount": 5.0})
    assert pdf[:5] == b"%PDF-"
