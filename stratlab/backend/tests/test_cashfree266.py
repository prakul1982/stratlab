"""Release 266: payments through Cashfree, on once its two keys are set. Nothing here talks to Cashfree: a small stand-in answers as its documents say."""
import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import billing, cashfree, db, deck_pass, lifecycle, main, offers, pay_pause, plan_pass, plans, pricing
from app.config import settings
from tests import world as W
from tests.fake_db import headers

FREE, PRO = headers("free-token"), headers("pro-token")
PHONE = {"phone": "98765 43210"}
SECRET = "cfsk_ma_prod_secret"


class Cashfree:
    def __init__(self):
        self.orders, self.pays, self.refunds, self.down = {}, {}, {}, False

    def request(self, method, url, json=None, timeout=None, headers=None):
        assert url.startswith("https://api.cashfree.com/pg/orders") and headers["x-client-secret"] == SECRET
        if self.down:
            raise httpx.ConnectTimeout("no answer")
        bits = url.split("/pg/orders")[1].strip("/").split("/")
        if method == "POST":
            self.orders[json["order_id"]] = {**json, "order_status": "ACTIVE", "payment_session_id": "session_1"}
            return httpx.Response(200, json=self.orders[json["order_id"]])
        oid = bits[0]
        if oid not in self.orders:
            return httpx.Response(404, json={"message": "order not found"})
        got = self.orders[oid] if len(bits) == 1 else self.refunds.get(oid, []) if bits[1] == "refunds" else self.pays.get(oid, [])
        return httpx.Response(200, json=next(p for p in got if str(p["cf_payment_id"]) == bits[2]) if len(bits) == 3 else got)

    def pay(self, oid, amount=None, status="SUCCESS"):
        self.pays.setdefault(oid, []).append({"cf_payment_id": str(1000 + sum(len(v) for v in self.pays.values())), "payment_status": status, "payment_currency": "INR",
                                              "payment_amount": self.orders[oid]["order_amount"] if amount is None else amount,
                                              "payment_completion_time": datetime.now(timezone.utc).isoformat()})
        if status == "SUCCESS":
            self.orders[oid]["order_status"] = "PAID"


@pytest.fixture
def cf(monkeypatch):
    world = W.build(monkeypatch)
    c = Cashfree()
    monkeypatch.setattr(settings, "CASHFREE_APP_ID", "1234abcd")
    monkeypatch.setattr(settings, "CASHFREE_SECRET_KEY", SECRET)
    monkeypatch.setattr(cashfree.httpx, "request", c.request)
    monkeypatch.setattr(lifecycle, "later", lambda *a, **k: None)
    pay_pause.forget()
    c.client = world["client"]
    yield c
    pay_pause.forget()
    world["close"]()


def tell(cf, kind, oid, secret=SECRET, **data):
    body = json.dumps({"type": kind, "event_time": "x", "data": {"order": {"order_id": oid}, **data}}).encode()
    stamp = "1767300000"
    sig = base64.b64encode(hmac.new(secret.encode(), stamp.encode() + body, hashlib.sha256).digest()).decode()
    return cf.client.post("/billing/cashfree", content=body, headers={"x-webhook-signature": sig, "x-webhook-timestamp": stamp})


def buy(cf, who=FREE, **more):
    return cf.client.post("/billing/subscribe", headers=who, json={"plan": "basic", "period": "month", **PHONE, **more})


def me(cf, who=FREE):
    return cf.client.get("/me", headers=who).json()


def days_left(cf):
    return (datetime.fromisoformat(me(cf)["billing"]["renews_or_ends"]) - datetime.now(timezone.utc)).days


def test_a_plan_is_one_payment_for_a_month_and_ends_by_itself(cf):
    d = buy(cf).json()
    assert d["provider"] == "cashfree" and d["session"] == "session_1" and d["mode"] == "production" and d["amount"] == 69900
    made = cf.orders[d["order_id"]]
    assert made["order_amount"] == 699 and made["customer_details"]["customer_phone"] == "9876543210" and made["order_tags"]["plan"] == "basic"
    assert me(cf)["billing"]["pending_order"] == d["order_id"] and me(cf)["paid_plan"] == "free"
    assert cf.client.post("/billing/order/settle", headers=FREE, json={"order_id": d["order_id"]}).json()["paid"] is False
    cf.pay(d["order_id"])
    assert cf.client.post("/billing/order/settle", headers=FREE, json={"order_id": d["order_id"]}).json()["paid"] is True
    got = me(cf)
    assert got["paid_plan"] == "basic" and 27 <= days_left(cf) <= 31
    b = got["billing"]
    assert b["one_payment"] and b["cancel_at_period_end"] and not b["given_by_owner"] and not b["pending_order"]
    until = b["renews_or_ends"]
    assert tell(cf, "PAYMENT_SUCCESS_WEBHOOK", d["order_id"]).status_code == 200
    assert me(cf)["billing"]["renews_or_ends"] == until                                  # told twice, counted once
    assert "nothing renews" in cf.client.post("/billing/cancel", headers=FREE).json()["detail"]["message"]


def test_the_event_alone_turns_it_on_and_is_never_taken_at_its_word(cf):
    d = buy(cf, period="year").json()
    assert d["amount"] == 499900
    tell(cf, "PAYMENT_SUCCESS_WEBHOOK", d["order_id"])                                   # signed, but Cashfree has no payment
    cf.pay(d["order_id"], status="FAILED")
    cf.pay(d["order_id"], amount=1)
    tell(cf, "PAYMENT_SUCCESS_WEBHOOK", d["order_id"])
    assert me(cf)["paid_plan"] == "free"
    assert tell(cf, "PAYMENT_SUCCESS_WEBHOOK", d["order_id"], secret="guess").status_code == 400
    cf.pay(d["order_id"])
    assert tell(cf, "PAYMENT_SUCCESS_WEBHOOK", d["order_id"]).status_code == 200
    assert me(cf)["paid_plan"] == "basic" and days_left(cf) >= 364


def test_paying_again_near_the_end_adds_time_and_a_refund_takes_its_own_back(cf):
    first = buy(cf).json()["order_id"]
    cf.pay(first)
    tell(cf, "PAYMENT_SUCCESS_WEBHOOK", first)
    uid = cf.orders[first]["order_tags"]["user_id"]
    db.update_profile(uid, current_period_end=(datetime.now(timezone.utc) + timedelta(days=60)).isoformat())
    assert buy(cf).status_code == 400                                                    # long before its end: nothing to sell
    db.update_profile(uid, current_period_end=(datetime.now(timezone.utc) + timedelta(days=5)).isoformat())
    second = buy(cf).json()["order_id"]
    cf.pay(second)
    tell(cf, "PAYMENT_SUCCESS_WEBHOOK", second)
    assert 32 <= days_left(cf) <= 36
    cf.refunds[second] = [{"refund_status": "SUCCESS", "refund_amount": 699}]
    tell(cf, "REFUND_STATUS_WEBHOOK", "", refund={"order_id": second})
    assert days_left(cf) in (4, 5) and me(cf)["paid_plan"] == "basic"
    cf.refunds[first] = [{"refund_status": "SUCCESS", "refund_amount": 100}]
    tell(cf, "REFUND_STATUS_WEBHOOK", "", refund={"order_id": first})
    assert me(cf)["paid_plan"] == "basic"                                                # part of it back: the plan stays
    cf.refunds[first] = [{"refund_status": "SUCCESS", "refund_amount": 699}]
    db.update_setting(plan_pass.PAYMENT + billing.cashfree.paid_id(first),
                      lambda raw: json.dumps({**json.loads(raw), "until": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()}))
    tell(cf, "REFUND_STATUS_WEBHOOK", "", refund={"order_id": first})
    assert me(cf)["paid_plan"] == "free"
    tell(cf, "PAYMENT_SUCCESS_WEBHOOK", first)
    assert me(cf)["paid_plan"] == "free"                                                 # the old event can't bring it back


def test_a_mobile_number_is_asked_for(cf):
    assert cf.client.post("/billing/subscribe", headers=FREE, json={"plan": "basic"}).json()["detail"]["code"] == "phone_needed"
    assert not cf.orders
    assert cashfree.phone("+91 98765-43210") == "9876543210" and cashfree.phone("+1 415 555 0100") == "+14155550100"
    for bad in ("12345", "5876543210", "+91 12345", ""):
        with pytest.raises(Exception):
            cashfree.phone(bad)


def test_one_persons_order_is_no_one_elses(cf):
    oid = buy(cf).json()["order_id"]
    assert cf.client.post("/billing/order/settle", headers=PRO, json={"order_id": oid}).status_code == 404
    assert cf.client.post("/billing/order/settle", headers=FREE, json={"order_id": "../orders"}).status_code == 404


def test_the_tax_pass_goes_the_same_way(cf):
    d = cf.client.post("/billing/tax-pass/order", headers=FREE, json=PHONE).json()
    told = {"razorpay_order_id": d["order_id"], "razorpay_payment_id": "", "razorpay_signature": ""}
    assert d["session"] and cf.client.post("/billing/tax-pass/verify", headers=FREE, json=told).status_code >= 400
    cf.pay(d["order_id"])
    assert cf.client.post("/billing/tax-pass/verify", headers=FREE, json=told).json()["tax_pass"]["until"]
    assert me(cf)["tax_pass"]


def test_a_companys_deck_goes_the_same_way(cf):
    p = db.find_profile("free") or next(iter(db.sb().table("profiles").select("*").execute().data))
    client = cashfree.Client({"id": p["id"], "email": "a@b.in", "phone": "9876543210"})
    d = deck_pass.create_order(p, "IN", "RELIANCE", "Reliance", client, "")
    assert d["session"] and deck_pass.recheck(p, "IN", "RELIANCE", client) is None
    cf.pay(d["order_id"])
    assert deck_pass.recheck(p, "IN", "RELIANCE", client)["until"]


def test_cashfree_not_answering_is_said_and_the_event_is_sent_again(cf):
    oid = buy(cf).json()["order_id"]
    cf.pay(oid)
    cf.down = True
    assert tell(cf, "PAYMENT_SUCCESS_WEBHOOK", oid).status_code == 503 and buy(cf, plan="pro").status_code == 502
    cf.down = False
    assert tell(cf, "PAYMENT_SUCCESS_WEBHOOK", oid).status_code == 200 and me(cf)["paid_plan"] == "basic"


def test_razorpays_addresses_close_and_every_price_is_in_rupees(cf):
    assert cf.client.post("/billing/webhook", content=b"{}").status_code == 410
    assert cf.client.post("/billing/verify", headers=FREE, json={"razorpay_payment_id": "a", "razorpay_subscription_id": "b", "razorpay_signature": "c"}).status_code == 410
    assert billing.enabled() and billing.yearly_enabled() and plans.offer_state()["provider"] == "cashfree"
    assert all(r["charged_in"] == "INR" == r["yearly_charged_in"] for r in pricing.table().values()) and pricing.plan_id("USD", "pro", "month") is None


def test_admins_sources_name_whoever_takes_the_payments(cf, monkeypatch):
    from app import source_health
    assert source_health.judge("payments", {})["label"] == "Cashfree" and "CASHFREE_APP_ID" in source_health.owner_action("payments", "Cashfree answered 401")
    monkeypatch.setattr(settings, "CASHFREE_SECRET_KEY", "")
    assert source_health.judge("payments", {})["label"] == "Razorpay" and "RAZORPAY_KEY_ID" in source_health.owner_action("payments", "401")


def test_the_student_price_needs_no_plan_made(cf, monkeypatch):
    monkeypatch.setattr(offers, "student_of", lambda uid: {"status": "approved", "mode": "price"})
    assert buy(cf, period="year", offer="student").json()["amount"] == offers.STUDENT_PRICE["basic"] * 100
    assert buy(cf, period="year", offer=None).status_code == 409


def test_the_pause_stops_it_too_and_without_its_keys_nothing_changes(cf, monkeypatch):
    monkeypatch.setattr(settings, "PAYMENTS_PAUSED", True)
    assert buy(cf).status_code == 503 and not cf.orders
    monkeypatch.setattr(settings, "CASHFREE_SECRET_KEY", "")
    assert not cashfree.on() and plans.offer_state()["provider"] == "razorpay" and cf.client.post("/billing/cashfree", content=b"{}").status_code == 503
    assert not re.search("cashfree", str(type(billing.client())), re.I)


def test_basic_paid_late_never_cuts_pro_short(cf):
    old = buy(cf).json()["order_id"]
    new = buy(cf, plan="pro").json()["order_id"]
    for oid in (new, old):
        cf.pay(oid)
        tell(cf, "PAYMENT_SUCCESS_WEBHOOK", oid)
    assert me(cf)["paid_plan"] == "pro" and any("refund this payment" in str(x.get("why")) for x in cashfree.log())


def test_test_keys_on_the_live_site_are_for_the_owner_alone(cf, monkeypatch):
    monkeypatch.setattr(settings, "CASHFREE_APP_ID", "TEST1234")
    monkeypatch.setattr(main.indexnow, "live", lambda: True)
    assert cashfree.mode() == "test"
    for path, body in (("/billing/subscribe", {"plan": "pro", **PHONE}), ("/billing/tax-pass/order", PHONE), ("/billing/deck-pass/order", {"region": "IN", "symbol": "TCS", **PHONE})):
        assert cf.client.post(path, headers=FREE, json=body).status_code == 503, path
    assert not cf.orders


def test_a_month_later_is_the_same_day_or_the_months_last():
    at = lambda *d: datetime(*d, tzinfo=timezone.utc)           # noqa: E731
    assert plan_pass._later(at(2027, 1, 31), "month") == at(2027, 2, 28) and plan_pass._later(at(2026, 12, 15), "month") == at(2027, 1, 15)
    assert plan_pass._later(at(2028, 2, 29), "year") == at(2029, 2, 28)
