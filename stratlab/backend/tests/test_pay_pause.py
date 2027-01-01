"""Pause new payments (owner, 29 Dec 2026: "stop accepting payment for now"): one switch in Admin, or PAYMENTS_PAUSED on the server. While it
is on, every way to start an order or a subscription is refused with one clear answer, before anything reaches Razorpay; everything about a
payment already made or begun goes on; prices stay on the pages. Razorpay is stubbed: nothing leaves these tests."""
import ast
import hashlib
import hmac
import json
import pathlib
import re
from datetime import datetime
from types import SimpleNamespace

import pytest

from app import billing, db, deck_pass, lifecycle, main, offers, pay_pause, plans, tax_pass
from app.config import settings
from tests import world as W
from tests.fake_db import headers

APP = pathlib.Path(main.__file__).parent
FREE, PRO, ADMIN = headers("free-token"), headers("pro-token"), headers("admin-token")
IDS = {"founding_basic_year": "plan_FoundBasic1", "founding_pro_year": "plan_FoundPro1", "student_basic_year": "plan_StudentBasic1"}


def sign(body: bytes, secret="whsec") -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class Razorpay:
    """Orders, subscriptions and payments as Razorpay keeps them; `made` is everything that would charge somebody."""

    def __init__(self):
        self.made, self.subs, self.orders, self.payments, self.cancelled = [], {}, {}, {}, []
        me = self

        def sub_create(body):
            sid = f"sub_{len(me.subs) + 1}"
            me.made.append(sid)
            me.subs[sid] = {"id": sid, "status": "created", **body}
            return me.subs[sid]

        def order_create(body):
            oid = f"order_{len(me.orders) + 1}"
            me.made.append(oid)
            me.orders[oid] = {"id": oid, **body}
            return me.orders[oid]

        def cancel(sid, body):
            me.cancelled.append((sid, body))

        def good(got, message, secret):
            from razorpay.errors import SignatureVerificationError
            if not hmac.compare_digest(got, sign(message.encode(), secret)):
                raise SignatureVerificationError("bad")
        self.subscription = SimpleNamespace(create=sub_create, fetch=lambda sid: me.subs.get(sid), cancel=cancel)
        self.order = SimpleNamespace(create=order_create, fetch=lambda oid: me.orders[oid],
                                     payments=lambda oid: {"items": [p for p in me.payments.values() if p.get("order_id") == oid]})
        self.payment = SimpleNamespace(fetch=lambda pid: me.payments[pid])
        self.utility = SimpleNamespace(
            verify_webhook_signature=lambda body, sig, secret: good(sig, body, secret),
            verify_payment_signature=lambda d: good(d["razorpay_signature"], f"{d['razorpay_order_id']}|{d['razorpay_payment_id']}", "keysec"),
            verify_subscription_payment_signature=lambda d: good(d["razorpay_signature"], f"{d['razorpay_payment_id']}|{d['razorpay_subscription_id']}", "keysec"))

    def pay(self, pid, **more):
        self.payments[pid] = {"id": pid, "currency": "INR", "status": "captured", "amount_refunded": 0, "created_at": 1793000000, **more}
        return self.payments[pid]


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(lifecycle, "BACKGROUND", False)
    plans._promo.update(read_at=0.0, until=None)
    for k, v in (("RAZORPAY_KEY_ID", "rzp_test_x"), ("RAZORPAY_KEY_SECRET", "keysec"), ("RAZORPAY_WEBHOOK_SECRET", "whsec"), ("RAZORPAY_PLAN_BASIC", "plan_B"),
                 ("RAZORPAY_PLAN_PRO", "plan_P"), ("RAZORPAY_PLAN_PRO_YEAR", "plan_PY"), ("PAYMENTS_PAUSED", False)):
        monkeypatch.setattr(settings, k, v)
    db.set_setting(offers.PLANS_KEY, json.dumps(IDS))
    offers.forget()
    rz = Razorpay()
    monkeypatch.setattr(billing, "client", lambda: rz)
    monkeypatch.setattr(deck_pass, "check", lambda r, s, n: None)
    world["rz"] = rz
    pay_pause.forget()
    yield world
    offers.forget()
    pay_pause.forget()
    world["close"]()


def switch(w, on: bool, h=ADMIN):
    return w["client"].put("/admin/payments-pause", headers=h, json={"on": on})


def post(w, path, h, body=None):
    return w["client"].post(path, headers=h, json=body)


# every way a person can start paying: (route, who asks, what they send)
BUY = {
    "a plan, monthly": ("/billing/subscribe", FREE, {"plan": "basic", "period": "month"}),
    "a plan, yearly": ("/billing/subscribe", FREE, {"plan": "basic", "period": "year"}),
    "the founding price": ("/billing/subscribe", FREE, {"plan": "pro", "period": "year", "offer": "founding"}),
    "another plan": ("/billing/subscribe", PRO, {"plan": "basic", "period": "month"}),
    "the tax pass": ("/billing/tax-pass/order", FREE, None),
    "one company's deck": ("/billing/deck-pass/order", FREE, {"region": "IN", "symbol": "TCS"}),
}


@pytest.mark.parametrize("what", BUY)
def test_each_way_to_pay_refuses_while_paused_and_works_when_on_again(w, what):
    path, who, body = BUY[what]
    assert switch(w, True).status_code == 200
    r = post(w, path, who, body)
    assert r.status_code == 503 and r.json()["detail"] == {"code": "payments_paused", "message": pay_pause.WORDS}, r.text
    assert w["rz"].made == []
    assert switch(w, False).status_code == 200
    r = post(w, path, who, body)
    assert r.status_code == 200, r.text
    assert len(w["rz"].made) == 1


def test_an_unpaid_checkout_from_before_is_not_opened_again_while_paused(w):
    first = post(w, "/billing/subscribe", FREE, {"plan": "basic"}).json()["subscription_id"]
    switch(w, True)
    assert post(w, "/billing/subscribe", FREE, {"plan": "basic"}).json()["detail"]["code"] == "payments_paused"
    switch(w, False)
    assert post(w, "/billing/subscribe", FREE, {"plan": "basic"}).json()["subscription_id"] == first


def test_the_servers_setting_holds_it_on_whatever_admin_says(w, monkeypatch):
    monkeypatch.setattr(settings, "PAYMENTS_PAUSED", True)
    assert post(w, "/billing/tax-pass/order", FREE).json()["detail"]["code"] == "payments_paused"
    v = w["client"].get("/admin/payments-pause", headers=ADMIN).json()
    assert v["paused"] and v["forced"] and not v["on"]
    r = switch(w, False)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "payments_forced"
    assert switch(w, True).json()["on"] is True             # kept, so it stays paused once the setting is taken off the server
    monkeypatch.setattr(settings, "PAYMENTS_PAUSED", False)
    assert post(w, "/billing/tax-pass/order", FREE).status_code == 503


# ---------- what goes on ----------
def hook(w, event, **entities):
    body = json.dumps({"event": event, "payload": {k: {"entity": v} for k, v in entities.items()}}).encode()
    return w["client"].post("/billing/webhook", content=body, headers={"X-Razorpay-Signature": sign(body)})


def test_a_plan_begun_before_the_pause_is_paid_renewed_invoiced_and_cancelled(w, monkeypatch):
    rz = w["rz"]
    monkeypatch.setattr(billing, "_confirmed", lambda sub: rz.subs.get(sub["id"]))
    invoiced = []
    monkeypatch.setattr(billing, "invoice_for", lambda profile, sub, payment: invoiced.append(payment["id"]))
    sid = post(w, "/billing/subscribe", FREE, {"plan": "basic"}).json()["subscription_id"]
    switch(w, True)
    rz.subs[sid].update(status="active", current_end=1893000000)
    rz.pay("pay_1", amount=69900)
    r = post(w, "/billing/verify", FREE, {"razorpay_payment_id": "pay_1", "razorpay_subscription_id": sid, "razorpay_signature": sign(f"pay_1|{sid}".encode(), "keysec")})
    assert r.status_code == 200, r.text
    me = lambda: w["client"].get("/me", headers=FREE).json()                    # noqa: E731
    assert me()["paid_plan"] == "basic"
    rz.subs[sid]["current_end"] = 1896000000
    assert hook(w, "subscription.charged", subscription=rz.subs[sid], payment=rz.pay("pay_2", amount=69900)).status_code == 200      # a renewal
    assert db.find_profile("u-free")["current_period_end"].startswith("2030-01-30") and invoiced == ["pay_1", "pay_2"]
    assert w["client"].get("/billing/invoices", headers=FREE).status_code == 200
    assert post(w, "/billing/cancel", FREE).status_code == 200 and rz.cancelled == [(sid, {"cancel_at_cycle_end": 1})]
    # a full refund still ends the plan
    db.set_setting(billing.PAYMENT_SUB + "pay_2", json.dumps({"sub": sid, "user": "u-free"}))
    assert hook(w, "refund.processed", refund={"payment_id": "pay_2", "amount": 69900}, payment={**rz.payments["pay_2"], "status": "refunded"}).status_code == 200
    assert db.find_profile("u-free")["plan_status"] == "refunded"


def test_a_one_time_order_made_before_the_pause_still_settles(w):
    rz = w["rz"]
    tax, deck = post(w, "/billing/tax-pass/order", FREE).json()["order_id"], post(w, "/billing/deck-pass/order", FREE, {"region": "IN", "symbol": "TCS"}).json()["order_id"]
    switch(w, True)
    rz.pay("pay_t", order_id=tax, amount=tax_pass.AMOUNT)
    r = post(w, "/billing/tax-pass/verify", FREE, {"razorpay_order_id": tax, "razorpay_payment_id": "pay_t", "razorpay_signature": sign(f"{tax}|pay_t".encode(), "keysec")})
    assert r.status_code == 200 and tax_pass.status("u-free")
    rz.pay("pay_d", order_id=deck, amount=deck_pass.AMOUNT)
    assert hook(w, "order.paid", payment=rz.payments["pay_d"]).status_code == 200
    assert deck_pass.holding("u-free", "IN", "TCS")
    assert post(w, "/billing/deck-pass/check", FREE, {"region": "IN", "symbol": "TCS"}).json()["held"]
    assert hook(w, "refund.processed", refund={"payment_id": "pay_d", "amount": deck_pass.AMOUNT}, payment={**rz.payments["pay_d"], "status": "refunded"}).status_code == 200
    assert not deck_pass.holding("u-free", "IN", "TCS")


# ---------- what the pages are told ----------
def test_prices_stay_and_the_pages_are_told_it_is_paused(w):
    before = w["client"].get("/pricing").json()
    assert before["offer"]["paused"] is False and before["offer"]["founding"]
    switch(w, True)
    after = w["client"].get("/pricing").json()
    assert after["offer"]["paused"] is True and after["offer"]["payments"] is True and after["offer"]["mode"] == before["offer"]["mode"]
    for k in ("currencies", "tax_pass", "deck_pass"):
        assert after[k] and after[k] == before[k]
    was, now = before["offer"]["founding"], after["offer"]["founding"]
    assert now["prices"] == was["prices"] and now["until"] == was["until"]                       # no price, no date moves
    assert now["line"] == was["line"] + " It can't be bought while payments are paused." and now["places"] == "" and "save" not in now["badge"]
    me = w["client"].get("/me", headers=FREE).json()
    assert me["offer"]["paused"] is True and me["billing_enabled"] is True


def test_payments_never_set_up_is_not_paused(w, monkeypatch):
    switch(w, True)
    monkeypatch.setattr(billing, "enabled", lambda: False)
    assert plans.offer_state()["paused"] is False and plans.offer_state()["mode"] == "early"


def test_an_email_that_leads_to_the_plans_says_so_and_no_founding_reminder_goes(w, monkeypatch):
    who = {"id": "u-free", "email": "a@example.com", "plan": "free"}
    assert pay_pause.WORDS not in lifecycle.build("promo_end", who)[2]
    switch(w, True)
    assert pay_pause.WORDS in " ".join(lifecycle.build("promo_end", who)[2].split())
    assert pay_pause.WORDS not in " ".join(lifecycle.build("day2", who)[2].split())
    # the founding price's reminder, due today to an active Free account, goes only while it can be bought
    ist = lambda *a: datetime(*a, tzinfo=lifecycle.IST)                         # noqa: E731
    now = ist(2026, 12, 24, 10)
    monkeypatch.setattr(lifecycle.db, "all_profiles", lambda: [{"id": "u-free", "email": "a@example.com", "plan": "free", "created_at": "2026-11-01T00:00:00+00:00"}])
    monkeypatch.setattr(lifecycle.alerts, "email_ready", lambda: True)
    monkeypatch.setattr(lifecycle, "growth_on", lambda: True)
    monkeypatch.setattr(offers, "_paying_ids", lambda: set())
    asked = []
    monkeypatch.setattr(lifecycle, "due", lambda p, now, record, seen, end, ran, **k: asked.append(k["founding_end"]) or [])
    lifecycle.sweep(now)
    switch(w, False)
    lifecycle.sweep(now)
    assert asked[0] is None and asked[1] is not None


# ---------- the switch ----------
def test_only_an_admin_turns_it_and_who_and_when_are_kept(w):
    for h in (FREE, PRO, {}):
        assert switch(w, True, h).status_code in (401, 403) and w["client"].get("/admin/payments-pause", headers=h).status_code in (401, 403)
    v = w["client"].get("/admin/payments-pause", headers=ADMIN).json()
    assert v["paused"] is v["on"] is v["forced"] is False and v["log"] == []                       # off unless turned on
    on = switch(w, True).json()
    assert on["paused"] and on["by"] and on["at"] and len(on["log"]) == 1
    assert switch(w, True).json()["log"] == on["log"]                                              # a second press changes nothing
    off = switch(w, False).json()
    assert not off["paused"] and [x["on"] for x in off["log"]] == [False, True] and all(x["by"] and x["at"] for x in off["log"])


def test_admins_overview_says_it(w):
    switch(w, True)
    assert w["client"].get("/admin/overview", headers=ADMIN).json()["server"]["payments_paused"] is True


def test_another_process_follows_within_seconds_and_an_order_at_once(w, monkeypatch):
    assert pay_pause.paused() is False                                                            # this process has read "off"
    db.set_setting(pay_pause.KEY, json.dumps({"on": True, "by": "x", "at": "y"}))                # another process turns it on
    with pytest.raises(pay_pause.PaymentsPaused):
        pay_pause.check()                                                                         # an order reads the switch itself
    pay_pause._kept.update(on=False, at=0.0 if pay_pause.time.monotonic() > pay_pause.TTL else None)
    assert pay_pause.TTL <= 10 and pay_pause.paused() is True


def test_when_the_switch_cannot_be_read_the_last_answer_stands_and_with_none_nothing_starts(w, monkeypatch):
    assert pay_pause.paused() is False
    monkeypatch.setattr(db, "get_setting", lambda k: (_ for _ in ()).throw(RuntimeError("down")))
    pay_pause.check()
    pay_pause.forget()
    with pytest.raises(pay_pause.PaymentsPaused):
        pay_pause.check()


def test_the_server_and_the_pages_say_the_same_words():
    page = (APP.parent.parent / "frontend" / "src" / "lib" / "payPause.ts").read_text()
    assert f'PAUSED_WORDS = "{pay_pause.WORDS}"' in page


# ---------- a new way to pay can't be added without the check ----------
# what makes somebody pay at Razorpay, by its SDK. `plan.create` only names a price; `addon` is a charge on a running subscription
CHARGES = re.compile(r"(?:^|\.)(?:order|subscription|payment_link|invoice|qrcode|token|registration_link|virtual_account|item)\.(?:create\w*|edit|update|resume|notify\w*|issue)$"
                     r"|\.payment\.(?:create\w*|capture\w*)$|\.createAddon$|\.create_addon$|\.create_registration_link$|\.create_recurring$")


def _dotted(node) -> str:
    parts = []
    while isinstance(node, (ast.Attribute, ast.Call)):
        if isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        else:
            node = node.func
    parts.append(node.id if isinstance(node, ast.Name) else "?")
    return ".".join(reversed(parts))


def charging(tree) -> list[tuple[str, int, bool]]:
    """[(function, line of the call that charges, whether pay_pause.check() is called before it)]"""
    out = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = [(n.lineno, _dotted(n.func)) for n in ast.walk(fn) if isinstance(n, ast.Call)]
        checks = [line for line, name in calls if name == "pay_pause.check"]
        out += [(fn.name, line, any(c < line for c in checks)) for line, name in calls if CHARGES.search("." + name)]
    return out


def razorpay_files() -> list[pathlib.Path]:
    """The server's files that can reach Razorpay: they name it, or take billing's client."""
    return [p for p in APP.rglob("*.py") if re.search(r"razorpay|billing\.client\(", p.read_text(), re.I)]


def test_everything_that_charges_checks_the_pause_first():
    found = {}
    for p in razorpay_files():
        for name, line, checked in charging(ast.parse(p.read_text())):
            found[f"{p.relative_to(APP)}:{name}"] = checked
            assert checked, f"{p.relative_to(APP)}:{line} ({name}) starts a payment without pay_pause.check() before it"
    assert set(found) == {"billing.py:create_subscription", "one_time.py:create_order"}, "a new way to pay: check it here and in BUY above"
    for p in APP.rglob("*.py"):                                     # and nobody goes round the SDK
        assert "api.razorpay.com" not in p.read_text(), p.name


def test_the_check_above_sees_a_missing_one():
    bad = "def buy(c):\n    billing.client().order.create({})\n"
    late = "def buy(c):\n    billing.client().subscription.create({})\n    pay_pause.check()\n"
    good = "def buy(c):\n    pay_pause.check()\n    c.order.create({})\n"
    link = "def buy(c):\n    c.payment_link.create({})\n"
    assert [charging(ast.parse(x))[0][2] for x in (bad, late, good, link)] == [False, False, True, False]


# every route that changes something about paying, and whether it starts a payment
STARTS = {"/billing/subscribe", "/billing/tax-pass/order", "/billing/deck-pass/order"}
GOES_ON = {"/billing/verify", "/billing/tax-pass/verify", "/billing/deck-pass/verify", "/billing/deck-pass/check", "/billing/checkout-event",
           "/billing/cancel", "/billing/webhook", "/billing/details", "/billing/cashfree", "/billing/order/settle"}
NOT_MONEY = {"/watch/order", "/push/subscribe"}            # the watchlist's row order, a phone's notifications


def test_every_billing_route_is_known_and_each_that_starts_a_payment_refuses(w):
    routes = {p for p, ms in main.app.openapi()["paths"].items() if set(ms) & {"post", "put", "patch", "delete"}
              and not p.startswith("/admin/") and re.search(r"billing|checkout|subscri|/order|/pay|purchase|coupon|upgrade", p)}
    assert {p for p in routes if "unsubscribe" not in p} - NOT_MONEY == STARTS | GOES_ON, "a new billing route: say here whether it starts a payment, and refuse it in the pause if so"
    assert {p for p, _, _ in BUY.values()} == STARTS
    # its place in the code: a route that starts one names the check itself, so nothing is worked out (a deck drawn, a try counted) first
    src = (APP / "main.py").read_text()
    for p in STARTS:
        body = src.split(f'@app.post("{p}")', 1)[1].split("\n@app.", 1)[0]
        assert "pay_pause.check()" in body, p


