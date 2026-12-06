"""pass146 (owner, 6 Dec: a tax pass, "keep a competitive pricing"): the tax tools for one payment, no subscription.

What it is: TAX_PASS_INR (₹499) once, for the paid tax features (FEATURES: advance tax amounts and the exemption facts, the tax report's
downloads, the ITR-ready schedules and pack, US stocks in Indian tax) until the 31 July after the purchase, the ITR due date, so one
payment covers the March instalment and the return. Nothing renews. Priced under the alternatives (Quicko's capital-gains filing plan is
₹999 one-time) and under one month of Basic, because StratLab works the figures out but does not file the return.

How it is paid: a Razorpay order (not a subscription) made when the person presses the button; Checkout pays it; the page sends the
payment back and verify() checks Razorpay's signature and the payment itself (its order, its amount, its state) before the pass is
granted. A signed "order.paid" or "payment.captured" webhook grants it too, after the same check against Razorpay's own copy, so a
closed tab still gets the pass. One grant per payment; a full refund or a lost dispute ends it. Each payment gets its invoice."""
import json
from datetime import date, datetime, timezone

from . import db

TAX_PASS_INR = 499
AMOUNT = TAX_PASS_INR * 100                 # paise
FEATURES = frozenset({"tax_tools", "tax_export", "itr_export", "us_tax"})
KEY = "taxpass:"                            # taxpass:<uid> = {"until", "payment", "order", "amount", "at", "ended"?}
ORDER = "taxpass:order:"                    # taxpass:order:<order id> = uid (made by us, for this person)
PAYMENT = "taxpass:payment:"                # taxpass:payment:<payment id> = uid (a refund or dispute finds its pass)
NAME = "Tax pass"


class PassError(ValueError):
    """A request about the pass that can't be done; the message says why."""


def until_for(day: date) -> date:
    """The 31 July after a purchase: a pass bought from April to December runs to the next year's 31 July; one bought from January to
    March to that year's (the return of the year that is ending is filed by then)."""
    return date(day.year + (1 if day.month >= 4 else 0), 7, 31)


def _row(uid: str) -> dict:
    got = db.json_value(db.get_setting(KEY + uid), {}) if uid else {}
    return got if isinstance(got, dict) else {}


def active_until(uid: str, today: date | None = None) -> date | None:
    """The last day of this person's pass, while it runs; None without one (or when it can't be read just now: a plan check never fails
    a page over it)."""
    try:
        row = _row(uid)
    except Exception as e:
        print("tax pass not read:", type(e).__name__)
        return None
    if not row.get("until") or row.get("ended"):
        return None
    try:
        end = date.fromisoformat(row["until"])
    except ValueError:
        return None
    return end if end >= (today or datetime.now(timezone.utc).date()) else None


def allows(profile: dict, feature: str) -> bool:
    """plans.allows for a person, with the pass: the plan's features, and the tax ones while a pass runs."""
    from .plans import allows as plan_allows
    if plan_allows(profile["_plan"], feature):
        return True
    return feature in FEATURES and active_until(profile.get("id") or "") is not None


def status(uid: str, today: date | None = None) -> dict | None:
    """For /me and Account: {"until", "features"} while a pass runs, else None."""
    end = active_until(uid, today)
    return {"until": end.isoformat(), "features": sorted(FEATURES)} if end else None


def offer(today: date | None = None) -> dict:
    """What the pages show: the price and the day a pass bought today would run to."""
    return {"price": TAX_PASS_INR, "currency": "INR", "until": until_for(today or datetime.now(timezone.utc).date()).isoformat(),
            "features": sorted(FEATURES)}


# ---------- paying ----------
def create_order(profile: dict, client, key_id: str, today: date | None = None) -> dict:
    """A Razorpay order for one pass, for this person, and what Checkout needs to open it."""
    uid = profile["id"]
    end = until_for(today or datetime.now(timezone.utc).date())
    have = active_until(uid, today)
    if have and have >= end:
        raise PassError(f"Your tax pass already runs to {have:%-d %b %Y}.")
    order = client.order.create({"amount": AMOUNT, "currency": "INR", "receipt": f"taxpass-{uid[:12]}-{int(datetime.now(timezone.utc).timestamp())}",
                                 "notes": {"user_id": uid, "kind": "tax_pass", "until": end.isoformat()}})
    db.set_setting(ORDER + order["id"], uid)
    return {"order_id": order["id"], "key_id": key_id, "amount": AMOUNT, "currency": "INR", "email": profile.get("email"),
            "name": "StratLab", "description": f"{NAME}: tax tools until {end:%-d %b %Y}", "until": end.isoformat()}


def _paid(payment: dict | None, order_id: str) -> bool:
    return (isinstance(payment, dict) and payment.get("order_id") == order_id and payment.get("status") in ("captured", "authorized")
            and int(payment.get("amount") or 0) == AMOUNT and (payment.get("currency") or "INR") == "INR")


def verify(profile: dict, order_id: str, payment_id: str, signature: str, client) -> dict:
    """The page's word that Checkout paid: Razorpay's signature, then the payment as Razorpay has it, then the pass. Idempotent."""
    if db.get_setting(ORDER + str(order_id or "")) != profile["id"]:
        raise PassError("That payment isn't for a tax pass started from this account.")
    client.utility.verify_payment_signature({"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": signature})
    payment = client.payment.fetch(payment_id)
    if not _paid(payment, order_id):
        raise PassError("Razorpay hasn't confirmed that payment yet. If money left your account, the pass turns on within a few minutes.")
    return grant(profile, payment)


def grant(profile: dict, payment: dict) -> dict:
    """The pass for one paid payment, once: its end is the 31 July after the payment (never earlier than a pass already held)."""
    uid = profile["id"]
    row = _row(uid)
    if row.get("payment") == payment["id"]:
        return status(uid) or {"until": row.get("until")}
    paid_on = datetime.fromtimestamp(int(payment.get("created_at") or datetime.now(timezone.utc).timestamp()), timezone.utc).date()
    end = until_for(paid_on)
    if row.get("until") and not row.get("ended"):
        end = max(end, date.fromisoformat(row["until"]))
    db.set_setting(KEY + uid, json.dumps({"until": end.isoformat(), "payment": payment["id"], "order": payment.get("order_id"),
                                          "amount": int(payment.get("amount") or 0), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
    db.set_setting(PAYMENT + payment["id"], uid)
    _invoice(profile, payment, end)
    return {"until": end.isoformat(), "features": sorted(FEATURES)}


def _invoice(profile: dict, payment: dict, end: date) -> None:
    """The payment's invoice and its receipt email; a failure is logged (the pass stands, and Admin can issue the invoice)."""
    try:
        from . import invoices, lifecycle
        inv = invoices.make(payment, profile, "tax_pass", end.isoformat())
        lifecycle.later(lifecycle.receipt, profile, inv, "tax_pass", end.isoformat())
    except Exception as e:
        print("tax pass invoice failed:", type(e).__name__, str(e)[:160])


def from_webhook(name: str, event: dict, client) -> bool:
    """A signed order.paid / payment.captured event for a pass: the order as Razorpay has it, then the grant. True when it was a pass's."""
    payload = event.get("payload") or {}
    payment = ((payload.get("payment") or {}).get("entity")) or {}
    order_id = payment.get("order_id") or ((payload.get("order") or {}).get("entity") or {}).get("id")
    uid = db.get_setting(ORDER + str(order_id or "")) if order_id else None
    if not uid:
        return False                                   # not an order this server made for a pass
    order = client.order.fetch(order_id)               # Razorpay's own copy, never only the event's word
    notes = order.get("notes") or {}
    if notes.get("kind") != "tax_pass" or notes.get("user_id") != uid or int(order.get("amount") or 0) != AMOUNT:
        return True
    if not _paid(payment, order_id):
        payment = next((p for p in (client.order.payments(order_id) or {}).get("items") or [] if _paid(p, order_id)), None)
        if not payment:
            return True
    profile = db.find_profile(uid)
    if profile:
        grant(profile, payment)
    return True


def reversed_payment(payment_id: str) -> bool:
    """A full refund or a lost dispute of a pass's payment ends that pass. True when the payment was a pass's."""
    uid = db.get_setting(PAYMENT + str(payment_id or ""))
    if not uid:
        return False
    row = _row(uid)
    if row.get("payment") == payment_id and not row.get("ended"):
        db.set_setting(KEY + uid, json.dumps({**row, "ended": "refunded"}))
    return True
