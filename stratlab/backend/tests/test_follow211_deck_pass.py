"""follow211, part B: one company's deck for ₹99. The price is the server's; the signed webhook, Checkout's signed answer and a look at the
person's own order each lead to one grant, one invoice and one receipt a payment; a refund ends it; a deck that can't be made is never sold; what is bought opens that one company and counts against nothing. Razorpay is stubbed: no
order or payment leaves these tests."""
import hashlib
import hmac
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app import billing, db, deck_pass as P, engine_door, invoices, lifecycle, one_time, plans, tax_pass
from app.company_engine import serve
from app.config import settings
from tests import world as W
from tests.fake_db import headers

FREE = headers("free-token")


class Razorpay:
    """Orders, payments and the webhook's signature as Razorpay keeps them."""

    def __init__(self):
        self.orders, self.payments = {}, {}
        me = self

        class Order:
            def create(self, body):
                oid = f"order_{len(me.orders) + 1}"
                me.orders[oid] = {"id": oid, **body}
                return me.orders[oid]

            def fetch(self, oid):
                return me.orders[oid]

            def payments(self, oid):
                return {"items": [p for p in me.payments.values() if p["order_id"] == oid]}

        class Payment:
            def fetch(self, pid):
                return me.payments[pid]

        class Utility:
            def verify_webhook_signature(self, body, sig, secret):
                from razorpay.errors import SignatureVerificationError
                if not hmac.compare_digest(sig, sign(body.encode(), secret)):
                    raise SignatureVerificationError("bad")

            def verify_payment_signature(self, d):
                from razorpay.errors import SignatureVerificationError
                if not hmac.compare_digest(d["razorpay_signature"], sign(f"{d['razorpay_order_id']}|{d['razorpay_payment_id']}".encode(), "keysec")):
                    raise SignatureVerificationError("bad")
        self.order, self.payment, self.utility = Order(), Payment(), Utility()

    def pay(self, oid, pid="pay_1", amount=9900, status="captured", day=None):
        self.payments[pid] = {"id": pid, "order_id": oid, "amount": amount, "currency": "INR", "status": status, "amount_refunded": 0,
                              "created_at": int((day or datetime.now(timezone.utc)).timestamp())}
        return self.payments[pid]


def sign(body: bytes, secret="whsec") -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(lifecycle, "BACKGROUND", False)
    plans._promo.update(read_at=0.0, until=None)
    rz = Razorpay()
    monkeypatch.setattr(billing, "client", lambda: rz)
    monkeypatch.setattr(billing, "enabled", lambda: True)
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "whsec")
    monkeypatch.setattr(P, "check", lambda r, s, n: None)
    world["rz"] = rz
    yield world
    world["close"]()


def order(w, sym="TCS", h=FREE, **more):
    return w["client"].post("/billing/deck-pass/order", headers=h, json={"region": "IN", "symbol": sym, **more})


def hook(w, name, payment, secret="whsec", **entities):
    body = json.dumps({"event": name, "payload": {"payment": {"entity": payment}, **entities}, "n": len(w["rz"].payments), "t": name}).encode()
    return w["client"].post("/billing/webhook", content=body, headers={"X-Razorpay-Signature": sign(body, secret)})


def page(w, oid, pid="pay_1", h=FREE, signature=None):
    """What the page posts after Checkout."""
    return w["client"].post("/billing/deck-pass/verify", headers=h, json={"razorpay_order_id": oid, "razorpay_payment_id": pid,
                                                                          "razorpay_signature": signature or sign(f"{oid}|{pid}".encode(), "keysec")})


def look(w, sym="TCS", h=FREE):
    return w["client"].post("/billing/deck-pass/check", headers=h, json={"region": "IN", "symbol": sym})


def held(w, sym="TCS", h=FREE):
    return w["client"].get(f"/billing/deck-pass/IN/{sym}", headers=h).json()["held"]


# ---------- the price and the order ----------
def test_the_price_is_the_servers_and_the_request_only_names_the_company(w):
    r = order(w, amount=100, price=1, until="2099-01-01")
    assert r.status_code == 200 and r.json()["amount"] == 9900 and r.json()["currency"] == "INR"
    o = w["rz"].orders[r.json()["order_id"]]
    assert o["amount"] == 9900 and o["notes"] == {"user_id": "u-free", "kind": "deck_pass", "company": "IN:TCS"} and len(o["receipt"]) <= 40
    assert w["client"].get("/pricing").json()["deck_pass"] == {"price": 99, "currency": "INR", "days": 30}


def test_off_unless_payments_are_on(w, monkeypatch):
    monkeypatch.setattr(billing, "enabled", lambda: False)
    assert order(w).status_code == 503 and w["client"].get("/pricing").json()["deck_pass"] is None and w["rz"].orders == {}


def test_only_for_someone_whose_plan_does_not_make_it(w):
    for tok in ("basic-token", "pro-token", "admin-token"):
        r = order(w, h=headers(tok))
        assert r.status_code == 409 and r.json()["detail"]["code"] == "deck_pass_not_needed", tok
    for i in range(plans.PLANS["basic"]["decks_per_month"]):               # Basic, the month's decks used up
        db.add_usage("u-basic", "deck")
    assert order(w, h=headers("basic-token")).status_code == 200
    db.add_usage("u-basic", "deck:IN:INFY")                                # ...but a company that already counts this month still downloads
    r = order(w, "INFY", headers("basic-token"))
    assert r.status_code == 409 and r.json()["detail"]["code"] == "deck_pass_not_needed"
    assert order(w, "NOPESYMBOL").status_code == 404
    assert w["client"].post("/billing/deck-pass/order", json={"symbol": "TCS"}).status_code == 401


# ---------- never sold when it can't be made ----------
def test_a_deck_that_cannot_be_made_is_never_sold(w, monkeypatch):
    def refuse(r, s, n):
        raise P.PassError(f"{n}'s deck isn't on sale: its figures aren't stored yet. Nothing was charged.", "deck_not_for_sale")
    monkeypatch.setattr(P, "check", refuse)
    r = order(w)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "deck_not_for_sale" and "Nothing was charged" in r.json()["detail"]["message"]
    monkeypatch.setattr(P, "check", lambda r, s, n: {"preparing": True, "retry_after": 7, "message": "Checking"})
    r = order(w)
    assert r.status_code == 202 and r.json()["preparing"] and r.headers["Retry-After"] == "7"
    assert w["rz"].orders == {}


@pytest.fixture
def engine(monkeypatch):
    """serve's four files and the kept build, each answering as set."""
    from app.theme_engine import best
    state = {"good": {"id": "good", "grade": "A", "score": 90, "counts": {"P0": 0}}, "pdf": b"%PDF", "pptx": b"PK", "xlsx": b"PK", "web": {"docspec_web": {}, "x": 1}, "asked": []}
    monkeypatch.setattr(best, "good_candidate", lambda *a, **k: (state["good"], object() if state["good"] else None))
    monkeypatch.setattr(best, "choose", lambda c: {"served": c[0]["id"] if c else None})
    monkeypatch.setattr(serve, "served_mode", lambda r, s: state.get("mode", "v2"))
    state["web"] = {"docspec_web": {"sections": [1]}}

    def file(r, s, fmt, name="", store=None, last_good=False, **k):
        state["asked"].append((fmt, last_good, k.get("runners")))
        return state["first"] if not last_good else state[fmt]
    monkeypatch.setattr(serve, "v2_file", file)
    monkeypatch.setattr(serve, "v2_workbook", lambda *a, **k: state["xlsx"])
    monkeypatch.setattr(serve, "v2_web", lambda *a, **k: state["web"])
    return state


def test_the_check_wants_all_four_from_a_build_that_passes(engine):
    assert P.check("IN", "TCS", "TCS") is None
    assert [a[0] for a in engine["asked"]] == ["pdf", "pptx"] and all(a[1] for a in engine["asked"])       # the kept passing build, nothing built
    for part, bad in (("pdf", serve.not_ready("TCS", "TCS")), ("pptx", None), ("xlsx", serve.workbook_not_ready("TCS", "TCS")), ("web", {"engine_web_fallback": "gates"})):
        was, engine[part] = engine[part], bad
        with pytest.raises(P.PassError) as e:
            P.check("IN", "TCS", "TCS")
        assert e.value.code == "deck_not_for_sale" and "Nothing was charged" in str(e.value), part
        engine[part] = was


def test_the_check_builds_from_what_is_stored_first_and_says_why_not(engine):
    engine["good"] = None
    engine["first"] = {"preparing": True, "retry_after": 10, "message": "x"}
    assert P.check("IN", "TCS", "TCS")["preparing"] and engine["asked"][-1] == ("pdf", False, None)           # no read is started for it
    engine["first"] = serve.not_stored("TCS", "TCS")
    with pytest.raises(P.PassError, match="figures aren't stored"):
        P.check("IN", "TCS", "TCS")
    engine["first"] = serve.not_ready("TCS", "TCS")                        # below the pass rule
    with pytest.raises(P.PassError, match="did not pass our checks"):
        P.check("IN", "TCS", "TCS")
    engine["first"] = b"%PDF"                                              # drawn, but no build kept as passing
    with pytest.raises(P.PassError, match="did not pass our checks"):
        P.check("IN", "TCS", "TCS")
    engine["mode"] = "last_good"
    n = len(engine["asked"])
    with pytest.raises(P.PassError):
        P.check("IN", "TCS", "TCS")
    assert len(engine["asked"]) == n                                       # the rollback builds nothing


# ---------- three ways in, one grant ----------
def test_the_signed_webhook_grants_once(w, monkeypatch):
    sent = []
    monkeypatch.setattr(lifecycle, "receipt", lambda prof, inv, plan, period: sent.append((prof["id"], inv["number"], plan, period)))
    oid = order(w).json()["order_id"]
    pay = w["rz"].pay(oid)
    c = w["client"]
    assert held(w) is None                                                 # paid, and nobody has told the server yet
    assert c.post("/billing/tax-pass/verify", headers=FREE, json={"razorpay_order_id": oid, "razorpay_payment_id": "pay_1", "razorpay_signature": "x"}).status_code == 409
    assert hook(w, "order.paid", pay, secret="wrong").status_code == 400 and held(w) is None
    assert hook(w, "order.paid", pay).status_code == 200
    until = (datetime.now(plans.IST).date() + timedelta(days=30)).isoformat()
    assert held(w)["until"] == until and held(w)["symbol"] == "TCS"
    assert c.get("/me", headers=FREE).json()["deck_passes"] == [{"region": "IN", "symbol": "TCS", "name": held(w)["name"], "until": until}]
    hook(w, "payment.captured", pay)                                       # Razorpay's second event for the same payment, and a replay
    hook(w, "order.paid", pay)
    assert P.from_webhook({"event": "order.paid", "payload": {"payment": {"entity": pay}}}, w["rz"])
    assert held(w)["until"] == until
    mine = invoices.of_user("u-free")
    assert len(mine) == 1 and mine[0]["total"] == 99 and mine[0]["item"]["description"].startswith("StratLab company deck, TCS: full analysis until ")
    assert {(s[0], s[1], s[2]) for s in sent} == {("u-free", mine[0]["number"], "deck_pass")}
    assert held(w, "INFY") is None and held(w, h=headers("basic-token")) is None
    r = order(w)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "deck_pass_held"


@pytest.mark.parametrize("change", [{"amount": 100}, {"status": "created"}, {"status": "failed"}, {"status": "refunded", "amount_refunded": 9900}, {"currency": "USD"}])
def test_a_payment_that_is_not_what_was_sold_grants_nothing(w, change):
    oid = order(w).json()["order_id"]
    pay = {**w["rz"].pay(oid), **change}
    w["rz"].payments["pay_1"] = pay
    # the event claims a good payment; Razorpay's own copy says otherwise
    assert hook(w, "payment.captured", {**pay, "amount": 9900, "status": "captured", "currency": "INR"}).status_code == 200
    r = page(w, oid)                                                       # nor by the page, signed or not, nor by looking the order up
    assert r.status_code == 409 and r.json()["detail"]["code"] == "payment_pending"
    assert look(w).json()["held"] is None
    assert held(w) is None and invoices.of_user("u-free") == []


@pytest.fixture
def receipts(monkeypatch):
    sent = []
    from app import alerts
    monkeypatch.setattr(alerts, "email_ready", lambda: True)
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html=None, headers=None: sent.append((to, subject)))
    return sent


ONE = [("free@example.com", "Receipt: StratLab company deck, TCS")]


@pytest.mark.parametrize("first", ["page", "webhook", "order"])
def test_whichever_comes_first_there_is_one_grant_one_invoice_and_one_receipt(w, receipts, first):
    oid = order(w).json()["order_id"]
    pay = w["rz"].pay(oid)
    ways = {"page": lambda: page(w, oid), "webhook": lambda: hook(w, "order.paid", pay), "order": lambda: look(w)}
    assert ways[first]().status_code == 200
    was = held(w)
    assert was and was["until"] == (datetime.now(plans.IST).date() + timedelta(days=30)).isoformat()
    for go in (*ways.values(), *ways.values()):
        assert go().status_code == 200
    hook(w, "payment.captured", pay)
    assert held(w) == was and len(invoices.of_user("u-free")) == 1 and receipts == ONE


def test_the_page_and_the_webhook_at_the_same_moment_grant_once(w, receipts):
    from concurrent.futures import ThreadPoolExecutor
    oid = order(w).json()["order_id"]
    pay = w["rz"].pay(oid)
    kept = db.get_setting(P.ORDER + oid)
    event = {"payload": {"payment": {"entity": pay}}}
    with ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(P._settle, kept, oid, "pay_1", w["rz"]) if i % 2 else pool.submit(P.from_webhook, event, w["rz"]) for i in range(8)]
        assert all(j.result() for j in jobs)
    item = json.loads(db.get_setting(P.KEY + "u-free"))["items"]["IN:TCS"]
    assert len(item["payments"]) == 1 and len(invoices.of_user("u-free")) == 1 and receipts == ONE


def test_the_page_needs_razorpays_signature_and_an_order_of_its_own(w):
    oid = order(w).json()["order_id"]
    w["rz"].pay(oid)
    r = page(w, oid, signature="0" * 64)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "payment_not_verified" and held(w) is None
    other = headers("basic-token")                                         # another person with a rightly signed answer
    assert page(w, oid, h=other).status_code == 409 and held(w, h=other) is None and held(w) is None
    assert look(w, h=other).json()["held"] is None and held(w) is None
    assert page(w, "order_nobody").status_code == 409
    assert w["client"].post("/billing/deck-pass/verify", json={"razorpay_order_id": oid, "razorpay_payment_id": "pay_1", "razorpay_signature": "x"}).status_code == 401
    # a payment of another order, rightly signed for this one, is not this order's
    w["rz"].pay("order_else", "pay_2")
    assert page(w, oid, "pay_2").status_code == 409 and held(w) is None
    assert page(w, oid).json()["held"]["symbol"] == "TCS"


def test_an_authorized_payment_opens_it_as_it_does_the_tax_pass(w):
    oid = order(w).json()["order_id"]
    w["rz"].pay(oid, status="authorized")
    assert page(w, oid).status_code == 200 and held(w)


def test_a_tab_closed_after_paying_is_made_good_on_the_next_visit(w, monkeypatch):
    c = w["client"]
    assert c.get("/me", headers=FREE).json()["deck_orders"] == []
    assert look(w).json() == {"held": None}                                # no order: Razorpay isn't asked
    order(w)                                                               # shut without paying, then paid on a second try and the tab closed
    oid = order(w).json()["order_id"]
    w["rz"].pay(oid)
    assert c.get("/me", headers=FREE).json()["deck_orders"] == [{"region": "IN", "symbol": "TCS"}] and held(w) is None
    assert look(w, "INFY").json()["held"] is None
    assert look(w).json()["held"]["symbol"] == "TCS"
    assert c.get("/me", headers=FREE).json()["deck_orders"] == []


def test_looking_it_up_is_throttled_and_old_orders_are_left_alone(w):
    order(w)
    codes = [look(w).status_code for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[20:] == [429, 429]
    old = (datetime.now(timezone.utc) - timedelta(days=P.ORDER_DAYS, hours=1)).isoformat(timespec="seconds")
    db.update_setting(P.KEY + "u-free", lambda raw: json.dumps({**json.loads(raw), "orders": [{**o, "at": old} for o in json.loads(raw)["orders"]]}))
    assert P.open_orders("u-free") == [] and look(w).status_code == 200    # nothing to look up: nothing asked
    for i in range(P.ORDERS_KEPT + 4):
        P.create_order({"id": "u-x", "email": "x@y.in"}, "IN", f"S{i}", "S", w["rz"], "k")
    assert len(json.loads(db.get_setting(P.KEY + "u-x"))["orders"]) == P.ORDERS_KEPT


def test_an_order_that_is_not_ours_or_was_changed_grants_nothing(w):
    assert not P.from_webhook({"payload": {"payment": {"entity": {"id": "p", "order_id": "order_x", "amount": 9900, "status": "captured"}}}}, w["rz"])
    oid = order(w).json()["order_id"]
    pay = w["rz"].pay(oid)
    for notes in ({"user_id": "u-basic", "kind": "deck_pass", "company": "IN:TCS"}, {"user_id": "u-free", "kind": "deck_pass", "company": "IN:INFY"}, {"kind": "tax_pass"}):
        was, w["rz"].orders[oid]["notes"] = w["rz"].orders[oid]["notes"], notes
        assert P.from_webhook({"payload": {"payment": {"entity": pay}}}, w["rz"]) and held(w) is None
        w["rz"].orders[oid]["notes"] = was
    # a price that changed after the order was made: the buyer gets what they paid for
    kept = json.loads(db.get_setting(P.ORDER + oid))
    assert kept["amount"] == 9900
    db.set_setting(P.ORDER + oid, json.dumps({**kept, "amount": 14900}))
    assert P.from_webhook({"payload": {"payment": {"entity": pay}}}, w["rz"]) and held(w) is None
    db.set_setting(P.ORDER + oid, json.dumps(kept))
    assert P.from_webhook({"payload": {"payment": {"entity": pay}}}, w["rz"]) and held(w)


def test_a_second_payment_for_the_same_company_adds_its_days(w):
    p = db.get_profile("u-free")
    day = datetime(2026, 12, 23, 6, tzinfo=timezone.utc)
    rz = w["rz"]
    assert P.grant(p, "IN", "TCS", "TCS", rz.pay("o1", "pay_a", day=day)) and P.grant(p, "IN", "TCS", "TCS", rz.pay("o2", "pay_b", day=day))
    assert not P.grant(p, "IN", "TCS", "TCS", rz.payments["pay_a"])
    assert P.active_until("u-free", "IN", "TCS", date(2026, 12, 23)) == date(2027, 2, 21)
    assert P.reversed_payment("pay_b")
    assert P.active_until("u-free", "IN", "TCS", date(2026, 12, 23)) == date(2027, 1, 22)
    assert P.active_until("u-free", "IN", "TCS", date(2027, 1, 22)) and P.active_until("u-free", "IN", "TCS", date(2027, 1, 23)) is None


# ---------- what it opens ----------
def test_it_opens_that_company_and_counts_against_nothing(w, monkeypatch):
    c = w["client"]
    from app import main
    from tests import fake_fundamentals
    fake_fundamentals.install(monkeypatch, main.research_hub.screener)
    monkeypatch.setattr(main, "company_deck_reads", lambda *a: {})
    monkeypatch.setattr(serve, "v2_file", lambda *a, **k: engine_door.checked(b"%PDF-1.4"))          # (changed on purpose, ov252: a file the last check passed)
    monkeypatch.setattr(serve, "v2_workbook", lambda *a, **k: engine_door.checked(b"PK"))
    monkeypatch.setattr(serve, "v2_web", lambda *a, **k: {"engine_mode": "v2", "docspec_web": {"sections": []}})
    urls = ["/research/deep/{}/deck?format=pdf", "/research/deep/{}/deck?format=pptx", "/research/deep/{}/workbook"]
    for u in urls:
        assert c.get(u.format("TCS"), headers=FREE).status_code == 402, u
    assert c.get("/research/deep/TCS/web", headers=FREE).json() == {"engine_mode": "v2", "locked": True}
    db.add_usage("u-free", "deepdive")                                     # Free's one company of the month is already used
    db.add_usage("u-free", "deepdive:IN:INFY")
    P.grant(db.get_profile("u-free"), "IN", "TCS", "TCS", w["rz"].pay("o1"))
    before = (db.count_usage("u-free", "deck", lifecycle.EVER), db.count_usage("u-free", "deepdive", lifecycle.EVER))
    for u in urls:
        assert c.get(u.format("TCS"), headers=FREE).status_code == 200, u
        assert c.get(u.format("RELIANCE"), headers=FREE).status_code == 402, u        # that one company only
    pay = P._row("u-free")["items"]["IN:TCS"]["payments"][0]
    assert pay["downloaded"]["file"] == "pdf"                              # the first file sent is noted: it is no longer refunded on a change of mind
    assert "docspec_web" in c.get("/research/deep/TCS/web", headers=FREE).json()
    assert c.get("/research/deep/TCS", headers=FREE).status_code == 200
    assert (db.count_usage("u-free", "deck", lifecycle.EVER), db.count_usage("u-free", "deepdive", lifecycle.EVER)) == before
    assert P.reversed_payment("pay_1")
    assert c.get(urls[0].format("TCS"), headers=FREE).status_code == 402


# ---------- refunds, the receipt and Admin ----------
def test_a_full_refund_ends_it_and_a_partial_one_does_not(w):
    oid = order(w).json()["order_id"]
    pay = w["rz"].pay(oid)
    hook(w, "order.paid", pay)
    hook(w, "refund.processed", pay, refund={"entity": {"payment_id": "pay_1", "amount": 4000}})
    assert held(w)
    w["rz"].payments["pay_1"].update(status="refunded", amount_refunded=9900)
    hook(w, "refund.processed", w["rz"].payments["pay_1"], refund={"entity": {"payment_id": "pay_1", "amount": 9900}})
    assert held(w) is None
    assert P.from_webhook({"payload": {"payment": {"entity": pay}}}, w["rz"]) and held(w) is None              # and an old event can't bring it back
    assert page(w, oid).status_code == 409 and look(w).json()["held"] is None and held(w) is None              # nor the page, nor a look at the order
    v = w["client"].get("/admin/deck-passes", headers=headers("admin-token")).json()
    assert (v["sold"], v["running"], v["refunded"]) == (1, 0, 1)
    assert v["rows"][0]["user"] == "free@example.com" and v["rows"][0]["payment_id"] == "pay_1" and v["rows"][0]["state"] == "refunded"
    assert w["client"].get("/admin/deck-passes", headers=FREE).status_code in (403, 404)
    assert not P.reversed_payment("pay_other")
    assert order(w).status_code == 200                                     # it can be bought again


def test_the_tax_pass_is_untouched_by_it(w):
    d = tax_pass.create_order({"id": "u-free", "email": "a@b.in"}, w["rz"], "k")
    pay = w["rz"].pay(d["order_id"], "pay_t", amount=tax_pass.AMOUNT)
    hook(w, "order.paid", pay)
    assert tax_pass.active_until("u-free") and held(w) is None
    assert one_time.paid(pay, d["order_id"], tax_pass.AMOUNT) and not one_time.paid(pay, "order_other", tax_pass.AMOUNT)


def test_the_receipt_says_what_was_bought():
    subject, html, text = lifecycle.build("receipt", {"id": "u"}, {"plan": "deck_pass", "period": "2027-01-22|TCS|IN",
                                                                   "invoice": {"number": "SL/2026-27/0009", "total": 99, "currency": "INR"}})
    assert subject == "Receipt: StratLab company deck, TCS" and "yours until 22 Jan 2027" in text and "nothing renews" in text
    assert "/research/IN/TCS" in text and "₹99.00" in text
    assert P.period_words("x") == ("", "x")


# ---------- refunds (owner, 25 Dec 2026: "someone can just download and refund so put a cap") ----------
def test_the_first_download_ends_the_refund_and_admin_says_so(w, monkeypatch):
    monkeypatch.setattr(P, "TERMS_FROM", "2020-01-01")
    oid = order(w).json()["order_id"]
    w["rz"].pay(oid)
    assert page(w, oid).status_code == 200
    seen = lambda: w["client"].get("/admin/deck-passes", headers=headers("admin-token")).json()["rows"][0]     # noqa: E731
    assert seen()["refundable"] is True and seen()["downloaded_at"] is None
    assert P.downloaded("u-free", "IN", "TCS", "pdf") is True and P.downloaded("u-free", "IN", "TCS", "pptx") is False       # the first one is kept
    assert P.downloaded("u-free", "IN", "INFY", "pdf") is False and P.downloaded("u-basic", "IN", "TCS", "pdf") is False       # nothing bought
    assert seen()["refundable"] is False and seen()["downloaded_at"]
    assert held(w)["symbol"] == "TCS"                         # the deck itself stays theirs


def test_what_is_still_refunded():
    paid = datetime(2026, 12, 28, 6, 0, tzinfo=timezone.utc)
    row = {"at": paid.isoformat()}
    assert P.refundable(row, date(2027, 1, 4)) and not P.refundable(row, date(2027, 1, 5))
    assert not P.refundable({**row, "downloaded": {"at": "x"}}, date(2026, 12, 28)) and not P.refundable({**row, "ended": "refunded"}, date(2026, 12, 28))
    # bought on the earlier terms: downloaded or not
    assert P.refundable({"at": "2026-12-24T06:00:00+00:00", "downloaded": {"at": "x"}}, date(2026, 12, 26))


def test_a_download_is_never_lost_to_the_note(monkeypatch):
    monkeypatch.setattr(db, "get_setting", lambda k: 1 / 0)
    assert P.downloaded("u-free", "IN", "TCS", "pdf") is False
