"""Release 266 (owner, 1 Jan: "keep everything ready with Cashfree"): payments through Cashfree, switched on by its two keys in the server's settings
(CASHFREE_APP_ID, CASHFREE_SECRET_KEY) and by nothing else. While they are unset everything is paid through Razorpay, as before.

Everything is one payment for one thing: a plan for a month or a year (plan_pass.py), a company's deck, the tax pass. Cashfree renews by itself only once
it has turned UPI AutoPay on for the account, and then takes the first charge a day or two later, so that isn't used here.

Client answers the few calls the shops make of Razorpay's own client, in its shapes (paise, "captured", notes), so the deck, the tax pass, invoices
and refunds are one code for both. Nothing the page or an event says is taken as paid: the order is always read again from Cashfree.
https://www.cashfree.com/docs/api-reference/payments/latest/overview"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import HTTPException
from razorpay.errors import BadRequestError, GatewayError, SignatureVerificationError

from . import db
from .config import settings

VERSION = "2025-01-01"
LIVE, TEST = "https://api.cashfree.com/pg", "https://sandbox.cashfree.com/pg"
ORDER_ID = re.compile(r"^sl_[0-9a-f]{24}$")          # every order this server makes at Cashfree
PAY = "cfpay_"                                       # a payment is known here by its order too: cfpay_<its number>_<order>
OPEN_FOR = timedelta(hours=24)                       # an order nobody paid closes by itself
LOG_KEY = "cashfree:log"                             # the last refunds and failures it told us of, for Admin
LOG = 100


def on() -> bool:
    return bool(settings.CASHFREE_APP_ID and settings.CASHFREE_SECRET_KEY)


def mode() -> str:
    """Cashfree's test keys say so in their own text."""
    return "test" if settings.CASHFREE_APP_ID.startswith("TEST") or settings.CASHFREE_SECRET_KEY.startswith("cfsk_ma_test_") else "live"


def phone(raw: str | None) -> str:
    """A number Cashfree takes: an Indian mobile's 10 digits, or one abroad with its + and country code. It refuses an order without one."""
    v = re.sub(r"[\s().-]", "", str(raw or ""))
    m = re.fullmatch(r"(?:\+?91|0)?([6-9]\d{9})", v)
    if m:
        return m.group(1)
    if re.fullmatch(r"\+(?!91)[1-9]\d{7,14}", v):
        return v
    raise HTTPException(400, {"code": "phone_needed", "message": "Enter your mobile number: 10 digits, or with + and the country code outside India. "
                                                                 "The payment service asks for it."})


def _call(method: str, path: str, body: dict | None = None):
    """One call; a refusal is BadRequestError and no answer GatewayError, which every caller already handles."""
    try:
        r = httpx.request(method, (TEST if mode() == "test" else LIVE) + path, json=body, timeout=20, headers={
            "x-client-id": settings.CASHFREE_APP_ID, "x-client-secret": settings.CASHFREE_SECRET_KEY, "x-api-version": VERSION})
    except httpx.HTTPError as e:
        raise GatewayError(f"Cashfree didn't answer ({type(e).__name__})") from e
    if r.status_code >= 500 or r.status_code == 429:
        raise GatewayError(f"Cashfree answered {r.status_code}")
    try:
        got = r.json()
    except ValueError as e:
        raise GatewayError("Cashfree's answer couldn't be read") from e
    if r.status_code >= 400:
        raise BadRequestError(str((got.get("message") if isinstance(got, dict) else "") or f"Cashfree answered {r.status_code}")[:200])
    return got


def _paise(v) -> int:
    return round(float(v or 0) * 100)


def _unix(v) -> int | None:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return int((d if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))).timestamp())


def _own(order_id: str) -> str:
    if not ORDER_ID.match(str(order_id or "")):
        raise BadRequestError("Not an order made here.")
    return order_id


def _payment(p: dict, order_id: str) -> dict:
    """One of Cashfree's payments as the shops read a Razorpay one."""
    st, abroad = p.get("payment_status"), p.get("international_payment")
    return {"id": f"{PAY}{p.get('cf_payment_id')}_{order_id}", "order_id": order_id, "amount": _paise(p.get("payment_amount")),
            "currency": p.get("payment_currency") or "INR", "status": {"SUCCESS": "captured", "FAILED": "failed"}.get(st, "created"),
            "created_at": _unix(p.get("payment_completion_time") or p.get("payment_time")), "amount_refunded": 0,
            "international": bool(abroad.get("international")) if isinstance(abroad, dict) else bool(abroad)}


class _Orders:
    def __init__(self, buyer: dict):
        self.buyer = buyer

    def create(self, d: dict) -> dict:
        oid, b = "sl_" + secrets.token_hex(12), self.buyer
        site = settings.PUBLIC_SITE_URL
        got = _call("POST", "/orders", {
            "order_id": oid, "order_amount": round(d["amount"] / 100, 2), "order_currency": d.get("currency") or "INR",
            "customer_details": {"customer_id": re.sub(r"[^A-Za-z0-9]", "", str(b["id"]))[:50], "customer_phone": phone(b.get("phone")),
                                 **({"customer_email": b["email"]} if b.get("email") else {})},
            "order_meta": {"return_url": f"{site}/account?order={oid}"},
            "order_expiry_time": (datetime.now(timezone.utc) + OPEN_FOR).isoformat(timespec="seconds"),
            "order_tags": {k: str(v)[:255] for k, v in (d.get("notes") or {}).items() if v not in (None, "")}})
        return {"id": oid, "amount": d["amount"], "notes": d.get("notes") or {}, "session": got["payment_session_id"]}

    def fetch(self, order_id: str) -> dict:
        got = _call("GET", f"/orders/{_own(order_id)}")
        return {"id": order_id, "amount": _paise(got.get("order_amount")), "currency": got.get("order_currency") or "INR",
                "notes": got.get("order_tags") or {}, "status": str(got.get("order_status") or "").lower()}

    def payments(self, order_id: str) -> dict:
        if not ORDER_ID.match(str(order_id or "")):        # one begun at Razorpay before the change
            return {"items": []}
        return {"items": [_payment(p, order_id) for p in _call("GET", f"/orders/{order_id}/payments") or []]}


class _Payments:
    def fetch(self, pid: str) -> dict:
        """The payment as it is now, with what was given back of it."""
        m = re.fullmatch(PAY + r"(\d+)_(sl_[0-9a-f]{24})", str(pid or ""))
        if not m:
            raise BadRequestError("Not a payment made here.")
        out = _payment(_call("GET", f"/orders/{m.group(2)}/payments/{m.group(1)}"), m.group(2))
        back = [x for x in _call("GET", f"/orders/{m.group(2)}/refunds") or [] if x.get("refund_status") == "SUCCESS"]
        out["amount_refunded"] = sum(_paise(x.get("refund_amount")) for x in back)
        return out


class _Checks:
    @staticmethod
    def verify_payment_signature(_d: dict) -> None:
        """Cashfree's window signs nothing: what counts is the payment read from Cashfree itself, which the caller does next."""


class Client:
    def __init__(self, buyer: dict | None = None):
        self.order, self.payment, self.utility = _Orders(buyer or {}), _Payments(), _Checks()


def paid_id(order_id: str) -> str:
    """The order's payment that went through, or "" when there is none yet."""
    return next((p["id"] for p in Client().order.payments(order_id)["items"] if p["status"] == "captured"), "")


# ---------- its events ----------
def check_signature(body: bytes, signature: str, stamp: str) -> None:
    """base64(HMAC-SHA256(timestamp + the body as sent)), with the account's secret key."""
    want = base64.b64encode(hmac.new(settings.CASHFREE_SECRET_KEY.encode(), stamp.encode() + body, hashlib.sha256).digest()).decode()
    if not on() or not signature or not stamp or not hmac.compare_digest(want.encode(), signature.encode()):
        raise SignatureVerificationError("The signature doesn't match.")


def as_event(got: dict) -> dict | None:
    """A Cashfree event as the billing code reads one; None for what changes nothing here. Only the order's number and an ended dispute's result are
    taken from it: what was paid or given back is read from Cashfree."""
    data, kind = got.get("data") if isinstance(got.get("data"), dict) else {}, str(got.get("type") or "")
    part = lambda k: data[k] if isinstance(data.get(k), dict) else {}            # noqa: E731
    oid = part("order").get("order_id") or part("refund").get("order_id") or part("order_details").get("order_id")
    if not ORDER_ID.match(str(oid or "")):
        return None
    if kind.startswith("PAYMENT_SUCCESS"):
        return {"event": "order.paid", "payload": {"order": {"entity": {"id": oid}}}}
    name = None
    if part("refund"):
        name = "refund.processed"
    elif part("dispute"):
        lost = "MERCHANT_LOST" in str(part("dispute").get("dispute_status") or "").upper()
        name = "payment.dispute.lost" if lost else "payment.dispute.created" if kind == "DISPUTE_CREATED" else None
    pid = paid_id(oid) if name else ""
    return {"event": name, "payload": {"payment": {"entity": Client().payment.fetch(pid)}}} if pid else None


def note(kind: str, order_id: str, **more) -> None:
    """One line for Admin; the same line twice is kept once."""
    line = {"kind": kind, "order": order_id, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **more}

    def add(raw):
        rows = db.json_value(raw, [])
        rows = rows if isinstance(rows, list) else []
        if any(x.get("kind") == kind and x.get("order") == order_id and x.get("id") == more.get("id") for x in rows):
            return None
        return json.dumps([line, *rows][:LOG])
    try:
        db.update_setting(LOG_KEY, add)
    except Exception as e:
        print("cashfree: line for Admin not kept:", type(e).__name__)


def log() -> list[dict]:
    got = db.json_value(db.get_setting(LOG_KEY), [])
    return got if isinstance(got, list) else []


def handle_webhook(body: bytes, signature: str, stamp: str) -> None:
    from . import billing
    check_signature(body, signature, stamp)
    got = json.loads(body)
    if not isinstance(got, dict):
        raise ValueError("not an event")
    billing.heard(str(got.get("type") or ""))
    data = got.get("data") if isinstance(got.get("data"), dict) else {}
    order, pay = data.get("order") or {}, data.get("payment") or {}
    if str(got.get("type") or "").startswith("PAYMENT_FAILED") and ORDER_ID.match(str(order.get("order_id") or "")):
        note("failed", order["order_id"], id=str(pay.get("cf_payment_id") or ""), amount=float(pay.get("payment_amount") or 0), why=str(pay.get("payment_message") or "")[:160])
    event = as_event(got)
    if event:
        billing.act(event)


def check_setup() -> dict:
    """Admin's "Check the setup": whether Cashfree takes the keys. An order that can't exist is asked for: "not found" means the keys are good."""
    out = {"provider": "cashfree", "key_id": settings.CASHFREE_APP_ID[:6] + "…", "mode": mode(), "secret_length": len(settings.CASHFREE_SECRET_KEY),
           "webhook_secret_set": True, "keys_ok": False, "keys_error": None, "plans": [], "currencies": ["INR"],
           "international": {"enabled": None, "info": True, "detail": "Check in Cashfree's dashboard, Payment methods."}}
    try:
        r = httpx.get((TEST if mode() == "test" else LIVE) + "/orders/sl_" + "0" * 24, timeout=20, headers={
            "x-client-id": settings.CASHFREE_APP_ID, "x-client-secret": settings.CASHFREE_SECRET_KEY, "x-api-version": VERSION})
        out["keys_ok"] = r.status_code in (200, 404)
        if not out["keys_ok"]:
            out["keys_error"] = f"Cashfree answered {r.status_code}"
    except httpx.HTTPError as e:
        out["keys_error"] = f"Cashfree didn't answer ({type(e).__name__})"
    return out
