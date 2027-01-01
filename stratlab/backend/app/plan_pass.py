"""Release 266: Basic or Pro for one payment, a month or a year, while payments go through Cashfree (cashfree.py): nothing renews by itself and nothing is
left to cancel. The amount is this server's, from plans.py and the student price (offers.py), in rupees.

A payment is turned into time once, whichever tells of it first: Cashfree's event, or the page after paying. Paying again for the plan already held adds
the time at its end; a higher plan starts at once and replaces the lower. The time is kept on the profile as any plan's is, ending on its own."""
from __future__ import annotations

import calendar
import json
from datetime import datetime, timedelta, timezone

from . import db, invite_rewards, offers, one_time, product_analytics
from .plans import PLANS, effective_plan

KIND = "plan"
ORDER = "plan-pass:order:"         # + order id: what it was made for
PAYMENT = "plan-pass:pay:"         # + payment id: whose it is and the time it gave
AGAIN = timedelta(days=30)         # the plan held can be paid for again from this long before its end
WORD = {"month": "one month", "year": "one year"}


class PlanError(ValueError):
    """Nothing to sell: said to the person as it is."""


def _dt(v) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
    except ValueError:
        return None


def price(profile: dict, plan: str, period: str) -> tuple[int, str | None]:
    """(rupees, the offer it is at) for this person."""
    if plan == "basic" and period == "year":
        row = offers.student_of(profile["id"]) or {}
        if row.get("status") == "approved" and row.get("mode") == "price":
            return offers.STUDENT_PRICE["basic"], "student"
    return PLANS[plan]["price_year" if period == "year" else "price"], None


def one_payment(profile: dict) -> bool:
    """The plan held was bought this way."""
    return str(profile.get("razorpay_subscription_id") or "").startswith("sl_")


def can_pay_again(profile: dict, now: datetime | None = None) -> bool:
    end = _dt(profile.get("current_period_end"))
    return bool(one_payment(profile) and end and end - (now or datetime.now(timezone.utc)) <= AGAIN)


def create_order(profile: dict, plan: str, period: str, client, expect_offer=...) -> dict:
    """An order for one plan and period, and what the payment window needs."""
    have, now = effective_plan(profile), datetime.now(timezone.utc)
    if have == plan and not can_pay_again(profile, now):
        raise PlanError(f"You're already on {PLANS[plan]['name']}.")
    if have == "pro" and plan == "basic":
        raise PlanError("Your Pro plan is still running. You can buy Basic once it ends.")
    rupees, offer = price(profile, plan, period)
    if expect_offer is not ... and (None if expect_offer == "founding" and plan == "basic" else expect_offer) != offer:
        raise offers.OfferChanged(offer)
    what = {"uid": profile["id"], "plan": plan, "period": period, "amount": rupees * 100, **({"offer": offer} if offer else {})}
    order = one_time.create_order(client, rupees * 100, f"plan-{plan}-{period}", {"user_id": profile["id"], "kind": KIND, "plan": plan, "period": period}, ORDER,
                                  json.dumps(what))
    db.update_profile(profile["id"], pending_subscription_id=order["id"])        # looked up again if the page closes before the answer
    return {"order_id": order["id"], "key_id": "", "amount": rupees * 100, "currency": "INR", "email": profile.get("email"), "name": "StratLab",
            "description": f"{PLANS[plan]['name']} for {WORD[period]}", "plan": plan, "offer": offer, **one_time.window(order)}


def _later(at: datetime, period: str) -> datetime:
    """The same day a month or a year on (the month's last day when it has no such day)."""
    y, m = (at.year + 1, at.month) if period == "year" else (at.year + at.month // 12, at.month % 12 + 1)
    return at.replace(year=y, month=m, day=min(at.day, calendar.monthrange(y, m)[1]))


def from_webhook(event: dict, client) -> bool:
    """A paid order for a plan: read again from the payment service, then granted. True when the order was one of these."""
    kept, notes, payment = one_time.webhook(event, client, ORDER, KIND, lambda k: int(db.json_value(k, {}).get("amount") or 0))
    if kept is None:
        return False
    was = db.json_value(kept, {})
    if not payment or notes.get("user_id") != was.get("uid"):
        return True
    payment = client.payment.fetch(payment["id"])
    if not one_time.paid(payment, payment["order_id"], was["amount"]) or payment["amount_refunded"] >= was["amount"]:
        return True
    profile = db.find_profile(was["uid"])
    if profile:
        grant(profile, was, payment)
    return True


def grant(profile: dict, was: dict, payment: dict, now: datetime | None = None) -> None:
    """The time one payment bought, once: its start and end are fixed with the payment's own record, so a second telling sets the same end."""
    now, uid, plan, period = now or datetime.now(timezone.utc), profile["id"], was["plan"], was["period"]
    end = _dt(profile.get("current_period_end"))
    if plan == "basic" and effective_plan(profile, now) == "pro" and one_payment(profile) and not db.get_setting(PAYMENT + payment["id"]):
        from . import cashfree          # an old Basic order paid after Pro was bought: Pro is never cut short, and the money is for a person to give back
        cashfree.note("failed", payment["order_id"], id=payment["id"], amount=payment["amount"] / 100, why="Paid for Basic while Pro was running: refund this payment")
        return
    start = end if effective_plan(profile, now) == plan and one_payment(profile) and end and end > now else now
    made = json.dumps({"uid": uid, "plan": plan, "order": payment["order_id"], "from": start.isoformat(), "until": _later(start, period).isoformat()})
    row = json.loads(db.update_setting(PAYMENT + payment["id"], lambda raw: None if raw else made) or made)
    if not row.get("on"):
        db.update_profile(uid, plan=plan, plan_status="active", razorpay_subscription_id=payment["order_id"], current_period_end=row["until"],
                          cancel_at_period_end=True, **({"pending_subscription_id": None} if profile.get("pending_subscription_id") in (None, payment["order_id"]) else {}))
        db.set_setting(PAYMENT + payment["id"], json.dumps({**row, "on": True}))
        for what, f in (("trial", _end_trial), ("hand-given mark", _not_given)):
            try:
                f(uid)
            except Exception as e:
                print(f"plan for one payment: {what} not cleared:", str(e)[:120])
    one_time.invoice(profile, payment, plan, period + "_once")
    try:
        product_analytics.payment_completed(profile, payment, plan, period)
    except Exception as e:
        print("payment analytics failed:", str(e)[:160])
    invite_rewards.safe_paid(profile, payment)


def _end_trial(uid: str) -> None:
    from . import pro_trial
    pro_trial.end(uid, "paid")


def _not_given(uid: str) -> None:
    from . import admin
    admin.mark_granted(uid, False)


def reversed_payment(payment_id: str) -> bool:
    """A payment given back in full takes back what is left of the time it bought; with none of it left the plan ends. True when it was a plan's."""
    row = db.json_value(db.get_setting(PAYMENT + str(payment_id or "")), {})
    if not row:
        return False
    if row.get("ended"):
        return True
    db.set_setting(PAYMENT + payment_id, json.dumps({**row, "ended": "refunded"}))
    profile = db.find_profile(row["uid"])
    now = datetime.now(timezone.utc)
    if not profile or not one_payment(profile) or effective_plan(profile, now) != row["plan"]:
        return True
    end = _dt(profile["current_period_end"]) - max(timedelta(0), _dt(row["until"]) - max(_dt(row["from"]), now))
    if end > now + timedelta(minutes=5):          # another payment's time runs on
        db.update_profile(row["uid"], current_period_end=end.isoformat())
        return True
    from . import lifecycle, refunds
    db.update_profile(row["uid"], plan="free", plan_status="refunded", cancel_at_period_end=False)
    refunds.refunded(row["uid"], payment_id)
    lifecycle.later(lifecycle.plan_ended, profile, row["order"], row["plan"])
    return True
