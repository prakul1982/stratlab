"""Release 229 (owner, 25 Dec 2026: "someone can just download and refund so put a cap"; "Close it on plans too"): what is still refunded."""
from datetime import date, datetime, timezone

import pytest

from app import billing, db, invoices, plans, refunds as R
from tests import world as W
from tests.fake_db import headers

PAID, ASKED = date(2026, 12, 28), date(2026, 12, 30)


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    plans._promo.update(read_at=0.0, until=None)
    yield world
    world["close"]()


def inv(kind="plan", day=PAID, pid="pay_1"):
    return {"kind": kind, "date": day.isoformat(), "payment_id": pid, "item": {"description": "x"}}


def test_a_plan_is_refunded_until_a_deck_is_downloaded(w, monkeypatch):
    seen = []
    monkeypatch.setattr(db, "count_usage", lambda uid, kind, since: seen.append((uid, kind, since)) or 0)
    assert R.answer(inv(), "u-pro", ASKED)["refund"] is True
    assert seen == [("u-pro", R.PLAN_FILE, "2026-12-27T18:30:00+00:00")]              # from the start of that day in India
    R.answer({**inv(), "paid_at": "2026-12-28T09:00:00+00:00"}, "u-pro", ASKED)
    assert seen[-1][2] == "2026-12-28T09:00:00+00:00"                                  # what they downloaded on Free before paying isn't counted
    monkeypatch.setattr(db, "count_usage", lambda *a: 2)
    got = R.answer(inv(), "u-pro", ASKED)
    assert got["refund"] is False and got["why"] == "2 deck or Excel files downloaded since they paid."
    assert "tax file" in R.answer(inv("tax_pass"), "u-pro", ASKED)["why"]


def test_after_seven_days_never_and_the_earlier_terms_are_kept(w, monkeypatch):
    monkeypatch.setattr(db, "count_usage", lambda *a: 9)
    assert R.answer(inv(), "u-pro", date(2027, 1, 5))["refund"] is False
    old = inv(day=date(2026, 12, 24))
    assert R.answer(old, "u-pro", ASKED)["refund"] is True and R.answer(old, "u-pro", date(2027, 1, 2))["refund"] is False


def test_once_a_person_for_a_plan(w):
    R.refunded("u-pro", "pay_0")
    R.refunded("u-pro", "pay_0")
    assert len(db.json_value(db.get_setting(R.KEY + "u-pro"), [])) == 1
    assert R.answer(inv(), "u-pro", ASKED) == {"refund": False, "why": "A plan was refunded to them once before."}
    assert R.answer(inv(pid="pay_0"), "u-pro", ASKED)["why"] == "Refunded already."
    assert R.answer(inv("tax_pass"), "u-pro", ASKED)["refund"] is True                   # the tax pass is its own


def test_a_full_refund_of_a_plan_is_noted_from_the_webhook(w, monkeypatch):
    monkeypatch.setattr(billing, "_payment_owner", lambda e, p: ("sub_1", {"id": "u-pro", "plan": "pro", "razorpay_subscription_id": "sub_1"}))
    monkeypatch.setattr(billing, "client", lambda: 1 / 0)
    monkeypatch.setattr(billing.lifecycle, "later", lambda *a, **k: None)
    billing._end_plan({}, "pay_7")
    assert db.json_value(db.get_setting(R.KEY + "u-pro"), [])[0]["payment"] == "pay_7"


def test_a_download_is_counted_on_the_account_and_never_lost_to_the_count(w, monkeypatch):
    R.downloaded({"id": "u-pro~kid", "account_id": "u-pro"}, R.TAX_FILE)
    assert db.count_usage("u-pro", R.TAX_FILE, "2000-01-01") == 1
    monkeypatch.setattr(db, "add_usage", lambda *a: 1 / 0)
    R.downloaded({"id": "u-pro"}, R.PLAN_FILE)


def test_invoices_from_before_say_what_they_were_for():
    say = lambda d: R.kind_of({"item": {"description": d}})     # noqa: E731
    assert say("StratLab tax pass, tax tools until 31 Oct 2027, one-time") == "tax_pass"
    assert say("StratLab company deck, TCS: full analysis until 22 Jan 2027, one-time") == "deck_pass"
    assert say("StratLab Pro plan, monthly subscription") == "plan"


def test_admin_looks_a_person_up_and_nobody_else_can(w, monkeypatch):
    monkeypatch.setattr(invoices, "of_user", lambda uid: [{**inv(), "date": datetime.now(timezone.utc).date().isoformat(), "total": 999.0}] if uid == "u-pro" else [])
    c, h = w["client"], headers("admin-token")
    got = c.get("/admin/refund-check", params={"email": " PRO@example.com "}, headers=h).json()
    assert got["found"] and got["rows"][0]["payment_id"] == "pay_1" and got["rows"][0]["why"]
    assert c.get("/admin/refund-check", params={"email": "nobody@example.com"}, headers=h).json()["found"] is False
    assert c.get("/admin/refund-check", params={"email": "pro@example.com"}, headers=headers("pro-token")).status_code in (403, 404)
