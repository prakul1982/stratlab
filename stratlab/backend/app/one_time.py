"""follow211: what StratLab's one-time payments share: the tax pass (tax_pass.py) and one company's deck (deck_pass.py). Each is a Razorpay
order (never a subscription) whose amount the server sets; a signed webhook is matched to an order this server made for that person, checked
against Razorpay's own copy, never only the event's word; each payment gets one invoice and one receipt."""
from __future__ import annotations

from . import db, pay_pause

PAID = ("captured", "authorized")


def create_order(client, amount: int, receipt: str, notes: dict, key: str, keep: str) -> dict:
    """A Razorpay order for `amount` paise, remembered under `key`+its id as `keep` (whose it is, and what for)."""
    pay_pause.check()
    order = client.order.create({"amount": amount, "currency": "INR", "receipt": receipt[:40], "notes": notes})
    db.set_setting(key + order["id"], keep)
    return order


def window(order: dict) -> dict:
    """What the page needs beside the order to open Cashfree's window; nothing for Razorpay's."""
    from . import cashfree
    return {"provider": "cashfree", "session": order["session"], "mode": "sandbox" if cashfree.mode() == "test" else "production"} if order.get("session") else {}


def paid(payment: dict | None, order_id: str, amount: int) -> bool:
    """The payment is this order's, for exactly the amount asked, in rupees, and through."""
    return (isinstance(payment, dict) and payment.get("order_id") == order_id and payment.get("status") in PAID
            and int(payment.get("amount") or 0) == amount and (payment.get("currency") or "INR") == "INR")


def webhook(event: dict, client, key: str, kind: str, amount) -> tuple[str | None, dict, dict | None]:
    """(what was remembered with the order, the order's notes, its paid payment) for a signed order.paid / payment.captured event. The first
    is None when this server made no such order; the payment is None when the order or the payment isn't what was sold. `amount`: paise, or a
    function of what was remembered."""
    payload = event.get("payload") or {}
    payment = ((payload.get("payment") or {}).get("entity")) or {}
    order_id = payment.get("order_id") or ((payload.get("order") or {}).get("entity") or {}).get("id")
    kept = db.get_setting(key + str(order_id or "")) if order_id else None
    if not kept:
        return None, {}, None
    amount = amount(kept) if callable(amount) else amount
    order = client.order.fetch(order_id)               # Razorpay's own copy, never only the event's word
    notes = order.get("notes") or {}
    if notes.get("kind") != kind or int(order.get("amount") or 0) != amount:
        return kept, notes, None
    if not paid(payment, order_id, amount):
        payment = next((p for p in (client.order.payments(order_id) or {}).get("items") or [] if paid(p, order_id, amount)), None)
    return kept, notes, payment


def invoice(profile: dict, payment: dict, plan: str, period: str) -> None:
    """The payment's invoice and its receipt email; a failure is logged (what was bought stands, and Admin can issue the invoice)."""
    try:
        from . import invoices, lifecycle
        inv = invoices.make(payment, profile, plan, period)
        lifecycle.later(lifecycle.receipt, profile, inv, plan, period)      # once a payment (lifecycle's own record)
    except Exception as e:
        print(f"{plan} invoice failed:", type(e).__name__, str(e)[:160])
