"""Pause new payments (owner, 29 Dec 2026: "stop accepting payment for now", until a new payment account is ready).

One switch, off unless it is turned on: Admin → Money → Payments (KEY in app_settings, with who and when), or PAYMENTS_PAUSED=true in the
server's environment, which holds it on whatever Admin says. While it is on, nothing starts a new order, subscription or charge: every place
that makes one at Razorpay calls check() first (tests/test_pay_pause.py finds one that doesn't). It is not "payments off" (billing.enabled):
prices stay on the pages, and everything about a payment already made or begun goes on: Checkout's answer, webhooks, renewals, cancelling,
refunds and invoices.

The pages read paused() through offer_state (/pricing and /me), kept for TTL seconds in each process; check() reads the switch itself, so an
order is refused from the moment it is turned on."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from fastapi import HTTPException

from . import db
from .config import settings

KEY = "payments:paused"          # {"on": bool, "by": admin's address, "at": time, "log": [the last LOG changes, newest first]}
CODE = "payments_paused"
# the one wording, in every page, email and refusal (frontend src/lib/payPause.ts PAUSED_WORDS: a test keeps the two equal)
WORDS = "Payments are paused for a short while as we update our payment system. Your account and all free features work as usual."
TTL = 5.0
LOG = 20
_kept: dict = {"at": None, "on": None}


class PaymentsPaused(HTTPException):
    """A new payment asked for while they are paused: 503 with CODE and the shared words, from whichever route."""

    def __init__(self):
        super().__init__(503, {"code": CODE, "message": WORDS})


def forget() -> None:
    _kept.update(at=None, on=None)


def forced() -> bool:
    """PAYMENTS_PAUSED holds the pause on, whatever Admin's switch says."""
    return settings.PAYMENTS_PAUSED


def _row() -> dict:
    got = db.json_value(db.get_setting(KEY), {})
    return got if isinstance(got, dict) else {}


def _read() -> bool:
    on = _row().get("on") is True
    _kept.update(at=time.monotonic(), on=on)
    return on


def paused() -> bool:
    """For the pages: whether new payments are paused, read at most every TTL seconds; the last answer while the database can't be read."""
    if forced():
        return True
    if _kept["at"] is None or time.monotonic() - _kept["at"] > TTL:
        try:
            return _read()
        except Exception as e:
            print("payments pause not read:", type(e).__name__)
            _kept["at"] = time.monotonic()
    return _kept["on"] is True


def check() -> None:
    """Called before anything that starts a payment: raises PaymentsPaused while they are paused. The switch is read now, not from the kept
    copy; when it can't be read the last answer stands, and with none yet nothing is started."""
    if forced():
        raise PaymentsPaused()
    try:
        on = _read()
    except Exception as e:
        print("payments pause not read:", type(e).__name__)
        on = _kept["on"] is not False
    if on:
        raise PaymentsPaused()


def set_on(on: bool, by: str | None) -> dict:
    """Admin's switch, with who and when. A press that changes nothing keeps the earlier record."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def change(raw):
        row = db.json_value(raw, {})
        row = row if isinstance(row, dict) else {}
        if (row.get("on") is True) == on:
            return None
        line = {"on": on, "by": by, "at": now}
        return json.dumps({**line, "log": [line, *(row.get("log") or [])][:LOG]})
    db.update_setting(KEY, change)
    forget()
    return admin_view()


def admin_view() -> dict:
    """For Admin: paused now, held on by the server's setting, the switch itself with who set it and when, and its earlier changes."""
    row = _row()
    return {"paused": forced() or row.get("on") is True, "forced": forced(), "on": row.get("on") is True, "by": row.get("by"), "at": row.get("at"),
            "log": row.get("log") or [], "words": WORDS}
