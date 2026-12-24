"""pass146 (owner, 6 Dec: a tax pass at a competitive price): ₹499 once, the tax features until the 31 October after the purchase (31 July until Release 226, the owner 25 Dec). Razorpay
is stubbed: no order or payment leaves this test."""
import json
from datetime import date, datetime, timezone

import pytest
from razorpay.errors import SignatureVerificationError

from app import db, invoices, lifecycle, tax_pass as P


@pytest.fixture(autouse=True)
def store(monkeypatch):
    kept: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    made = []
    monkeypatch.setattr(invoices, "make", lambda payment, user, plan, period: made.append((payment["id"], plan, period)) or {"number": "SL/2026-27/0001"})
    monkeypatch.setattr(lifecycle, "later", lambda *a, **k: None)
    kept["_invoices"] = made
    return kept


class Razorpay:
    """Answers like Razorpay for one order: create, the signature check, the payment and the order as Razorpay keeps them."""

    def __init__(self, paid=True, amount=P.AMOUNT, good_sig=True):
        self.orders, self.paid, self.amount, self.good_sig = {}, paid, amount, good_sig
        me = self

        class Order:
            def create(self, body):
                oid = f"order_{len(me.orders) + 1}"
                me.orders[oid] = {"id": oid, **body}
                return me.orders[oid]

            def fetch(self, oid):
                return me.orders[oid]

            def payments(self, oid):
                return {"items": [me.pay_of(oid)]}

        class Payment:
            def fetch(self, pid):
                return me.pay_of(next(iter(me.orders)))

        class Utility:
            def verify_payment_signature(self, body):
                if not me.good_sig:
                    raise SignatureVerificationError("bad")

        self.order, self.payment, self.utility = Order(), Payment(), Utility()

    def pay_of(self, oid):
        return {"id": "pay_1", "order_id": oid, "amount": self.amount, "currency": "INR",
                "status": "captured" if self.paid else "created", "created_at": int(datetime(2026, 12, 6, tzinfo=timezone.utc).timestamp())}

def _rz(**kw):
    return Razorpay(**kw)


ME = {"id": "u-free", "email": "a@b.in", "_plan": "free"}


def test_the_pass_runs_to_the_31_july_after_the_purchase():
    assert P.until_for(date(2026, 12, 6)) == date(2027, 10, 31)
    assert P.until_for(date(2027, 2, 10)) == date(2027, 10, 31)
    assert P.until_for(date(2027, 5, 1)) == date(2028, 10, 31)
    assert P.offer(date(2026, 12, 6)) == {"price": 499, "currency": "INR", "until": "2027-10-31", "features": sorted(P.FEATURES)}


def test_order_then_verify_turns_on_the_tax_features_once(store):
    rz = _rz()
    d = P.create_order(ME, rz, "rzp_key", date(2026, 12, 6))
    assert d["amount"] == 49900 and d["key_id"] == "rzp_key" and d["until"] == "2027-10-31"
    assert rz.orders[d["order_id"]]["notes"] == {"user_id": "u-free", "kind": "tax_pass", "until": "2027-10-31"}
    assert not P.allows(ME, "tax_tools")
    got = P.verify(ME, d["order_id"], "pay_1", "sig", rz)
    assert got["until"] == "2027-10-31"
    assert P.allows(ME, "tax_tools") and P.allows(ME, "itr_export") and P.allows(ME, "us_tax") and not P.allows(ME, "options")
    assert P.verify(ME, d["order_id"], "pay_1", "sig", rz)["until"] == "2027-10-31"
    assert store["_invoices"] == [("pay_1", "tax_pass", "2027-10-31")]                  # one invoice for one payment
    with pytest.raises(P.PassError):
        P.create_order(ME, rz, "rzp_key", date(2026, 12, 7))                          # already held to that day


def test_a_bad_signature_another_persons_order_or_an_unpaid_payment_turns_nothing_on():
    rz = _rz(good_sig=False)
    d = P.create_order(ME, rz, "k", date(2026, 12, 6))
    with pytest.raises(SignatureVerificationError):
        P.verify(ME, d["order_id"], "pay_1", "sig", rz)
    with pytest.raises(P.PassError):
        P.verify({**ME, "id": "u-other"}, d["order_id"], "pay_1", "sig", _rz())
    rz2 = _rz(paid=False)
    d2 = P.create_order(ME, rz2, "k", date(2026, 12, 6))
    with pytest.raises(P.PassError):
        P.verify(ME, d2["order_id"], "pay_1", "sig", rz2)
    rz3 = _rz(amount=100)
    d3 = P.create_order(ME, rz3, "k", date(2026, 12, 6))
    with pytest.raises(P.PassError):
        P.verify(ME, d3["order_id"], "pay_1", "sig", rz3)
    assert P.status("u-free") is None


def test_the_webhook_grants_it_from_razorpays_own_order_and_a_refund_ends_it(monkeypatch):
    rz = _rz()
    d = P.create_order(ME, rz, "k", date(2026, 12, 6))
    monkeypatch.setattr(db, "find_profile", lambda uid: dict(ME) if uid == "u-free" else None)
    event = {"event": "order.paid", "payload": {"payment": {"entity": rz.pay_of(d["order_id"])}}}
    assert P.from_webhook("order.paid", event, rz)
    assert P.status("u-free", date(2026, 12, 6)) == {"until": "2027-10-31", "features": sorted(P.FEATURES)}
    assert not P.from_webhook("payment.captured", {"payload": {"payment": {"entity": {"id": "pay_x", "order_id": "order_unknown"}}}}, rz)
    assert P.reversed_payment("pay_1") and P.status("u-free") is None and not P.allows(ME, "tax_tools")
    assert not P.reversed_payment("pay_sub")                                          # a subscription's payment: not the pass's


def test_a_pass_ends_after_its_day():
    rz = _rz()
    d = P.create_order(ME, rz, "k", date(2026, 12, 6))
    P.verify(ME, d["order_id"], "pay_1", "sig", rz)
    assert P.active_until("u-free", date(2027, 10, 31)) == date(2027, 10, 31)
    assert P.active_until("u-free", date(2027, 11, 1)) is None


def test_a_pass_sold_when_it_ended_in_july_runs_to_october_too(monkeypatch):
    """Release 226 (the owner, 25 Dec): the same price now runs to 31 October; one already sold isn't shorter, and isn't sold again."""
    rz = _rz()
    db.set_setting(P.KEY + "u-free", json.dumps({"until": "2027-07-31", "payment": "pay_old", "order": "order_old", "amount": 49900, "at": "2026-12-10T00:00:00+00:00"}))
    assert P.active_until("u-free", date(2027, 9, 15)) == date(2027, 10, 31)
    with pytest.raises(P.PassError, match="already runs to 31 Oct 2027"):
        P.create_order(ME, rz, "k", date(2026, 12, 26))
    db.set_setting(P.KEY + "u-free", json.dumps({"until": "2027-07-31", "payment": "pay_old", "ended": "refunded"}))
    assert P.active_until("u-free", date(2026, 12, 26)) is None, "a refunded pass stays ended"


def test_the_plan_checks_and_plan_info_see_the_pass(monkeypatch):
    from app import plans
    rz = _rz()
    d = P.create_order(ME, rz, "k", date(2026, 12, 6))
    assert not plans.allows_for(dict(ME), "tax_export")
    P.verify(ME, d["order_id"], "pay_1", "sig", rz)
    monkeypatch.setattr(plans, "plan_of", lambda p: "free")
    assert plans.allows_for(dict(ME), "tax_export") and not plans.allows_for(dict(ME), "options")


def test_invoice_and_receipt_word_a_tax_pass():
    body = invoices.__dict__["_day_words"]("2027-10-31")
    assert body == "31 Oct 2027"
