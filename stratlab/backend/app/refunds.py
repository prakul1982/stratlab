"""What is still refunded on a change of mind, for every kind of payment (owner, 25 Dec 2026: "someone can just download and refund so put a cap",
then "Close it on plans too"). The Cancellation and refunds page (frontend content/legal.ts) says the same rules in words:

- asked for within DAYS days of the payment;
- a plan: no deck or Excel model downloaded since that payment, and only once a person;
- the tax pass: no tax file downloaded since; a company deck: none of its files downloaded (deck_pass.refundable);
- a payment before TERMS_FROM keeps the terms it was sold on: DAYS days, downloaded or not.
A payment charged twice, or for something that doesn't work, is always refunded: the owner decides those, not this.

A download is one usage event ("file:deck", "file:tax") on the account; a refund made in Razorpay is noted from its signed webhook. Admin → Money looks a
person's payments up here before refunding one in Razorpay. Nothing here refunds, and nothing here ever stops a download."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone

from . import db
from .plans import IST

DAYS = 7
TERMS_FROM = "2026-12-26"
KEY = "refunds:u:"                          # refunds:u:<uid> = [{"payment", "at"}]: plan payments refunded in full
KEPT = 20
PLAN_FILE, TAX_FILE = "file:deck", "file:tax"


def downloaded(profile: dict, kind: str) -> None:
    """Note one file sent to this account (a family member's tax file is the account's own). Never raises."""
    try:
        db.add_usage(profile.get("account_id") or profile["id"], kind)
    except Exception as e:
        print("refunds: download not noted:", kind, type(e).__name__, str(e)[:100])


def refunded(uid: str, payment_id: str) -> None:
    """A plan's payment went back in full: the person's one change of mind is used. Once a payment; never raises."""
    def go(raw):
        got = [x for x in db.json_value(raw, []) or [] if isinstance(x, dict)]
        if any(x.get("payment") == payment_id for x in got):
            return None
        return json.dumps([*got, {"payment": payment_id, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}][-KEPT:])
    try:
        db.update_setting(KEY + uid, go)
    except Exception as e:
        print("refunds: not noted:", type(e).__name__, str(e)[:100])


def kind_of(inv: dict) -> str:
    """ "tax_pass", "deck_pass" or "plan", from an invoice (those made before it was kept say it in their words)."""
    said = str((inv.get("item") or {}).get("description") or "")
    return inv.get("kind") or ("tax_pass" if "tax pass" in said else "deck_pass" if "one-time" in said else "plan")


def answer(inv: dict, uid: str, today: date | None = None) -> dict:
    """{"refund": bool, "why"} for one payment's invoice, if its buyer asks today."""
    from . import deck_pass
    today = today or datetime.now(timezone.utc).astimezone(IST).date()
    paid = date.fromisoformat(str(inv.get("date"))[:10])
    kind, pid = kind_of(inv), inv.get("payment_id")
    if (today - paid).days > DAYS:
        return {"refund": False, "why": f"Paid more than {DAYS} days ago."}
    earlier = [x for x in db.json_value(db.get_setting(KEY + uid), []) or [] if isinstance(x, dict)]
    if any(x.get("payment") == pid for x in earlier):
        return {"refund": False, "why": "Refunded already."}
    if paid.isoformat() < TERMS_FROM:
        return {"refund": True, "why": f"Bought on the earlier terms: {DAYS} days, downloaded or not."}
    if kind == "deck_pass":
        return {"refund": True, "why": "None of its files downloaded."} if deck_pass.payment_refundable(uid, pid, today) else \
            {"refund": False, "why": "Its files were downloaded, or it was refunded already."}
    if kind == "plan" and earlier:
        return {"refund": False, "why": "A plan was refunded to them once before."}
    since = inv.get("paid_at") or datetime(paid.year, paid.month, paid.day, tzinfo=IST).astimezone(timezone.utc).isoformat()
    n = db.count_usage(uid, TAX_FILE if kind == "tax_pass" else PLAN_FILE, since)
    what = "tax file" if kind == "tax_pass" else "deck or Excel file"
    if n:
        return {"refund": False, "why": f"{n} {what}{'s' if n != 1 else ''} downloaded since they paid."}
    return {"refund": True, "why": f"No {what} downloaded since they paid."}


def admin_view(email: str, today: date | None = None) -> dict:
    """One person's payments, newest first, and whether each is still refunded: {"found", "email", "rows"}."""
    from . import invoices
    who = db.profile_by_email(email.strip().lower())
    if not who:
        return {"found": False, "email": email.strip()[:200], "rows": []}
    rows = []
    for inv in invoices.of_user(who["id"]):
        try:
            got = answer(inv, who["id"], today)
        except Exception as e:
            got = {"refund": None, "why": f"Couldn't be worked out ({type(e).__name__}): look at it by hand."}
        rows.append({"payment_id": inv.get("payment_id"), "date": inv.get("date"), "what": (inv.get("item") or {}).get("description"),
                     "total": inv.get("total"), "currency": inv.get("currency") or "INR", **got})
    return {"found": True, "email": who.get("email"), "rows": rows}
