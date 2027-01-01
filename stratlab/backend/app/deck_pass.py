"""follow211 (owner, 23 Dec: "can do for 99"): one company's deck for one payment, no plan.

What it buys: that one company's full analysis (the page, the PDF, the PowerPoint and the Excel model) for DAYS days, GST included, rebuilt
with its new filings in that time, for someone whose plan doesn't make it: Free, or a month's decks used up. Nothing renews.

How it is paid, as the tax pass is (one_time.py): a Razorpay order made when the person presses the button, its amount set here. Three ways
lead to the one grant (_settle), so a paid deck opens whichever arrives: the signed webhook; the page's word after Checkout, once Razorpay's
signature on it holds (verify); and a look at the person's own recent orders (recheck), for a tab closed before either. Each reads the
payment again from Razorpay: whole, not refunded, on an order this server made for that person and company. A payment is recorded once,
atomically, so granting twice is harmless. A full refund or a lost dispute ends that payment's days.

Refunds (owner, 25 Dec: "someone can just download and refund so put a cap"): in full within REFUND_DAYS days while none of its files has been
downloaded; the first download (downloaded(), noted on the payment) ends that. A payment charged twice, or a deck that doesn't open, is always
refunded. The owner refunds in Razorpay; Admin's table says which payments still can be.

Never sold when it can't be delivered: before the order is made, check() draws the four files from a build that passes the deck's own rule
(company_engine/serve.py). A company with no stored figures, or no build that passes, is said to be not on sale. The check reads what is
stored and starts no AI read."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from . import db, one_time
from .plans import IST

DECK_PASS_INR = 99                          # the one place its price is set (GST included)
AMOUNT = DECK_PASS_INR * 100                # paise
DAYS = 30
REFUND_DAYS = 7
TERMS_FROM = "2026-12-26"                  # a deck bought before this day keeps the terms it was sold on: downloaded or not, refunded within REFUND_DAYS
KIND = "deck_pass"
KEY = "deckpass:u:"                         # deckpass:u:<uid> = {"uid", "items": {"IN:TCS": {"name", "payments": [{"id", "order", "at", "from", "until", "ended"?}]}},
                                            #   "orders": [{"id", "co", "at"}]}  (made and not settled yet, newest last, ORDERS_KEPT at most)
ORDER = "deckpass:order:"                   # deckpass:order:<order id> = {"uid", "region", "symbol", "name", "amount"}
PAYMENT = "deckpass:payment:"               # deckpass:payment:<payment id> = {"uid", "co"} (a refund or dispute finds its pass)
ORDERS_KEPT = 10
ORDER_DAYS = 3                              # an order older than this is not looked up again (the webhook still settles it)
ADMIN_ROWS = 100


class PassError(ValueError):
    """A deck that can't be bought now; the message says why. `code` for the route."""

    def __init__(self, message: str, code: str = "deck_pass_refused"):
        super().__init__(message)
        self.code = code


def _today(today: date | None = None) -> date:
    return today or datetime.now(timezone.utc).astimezone(IST).date()


def _co(region: str, symbol: str) -> str:
    return f"{region}:{symbol}"


def _row(uid: str) -> dict:
    got = db.json_value(db.get_setting(KEY + uid), {}) if uid else {}
    return got if isinstance(got, dict) else {}


def _until(item: dict | None) -> date | None:
    """The last day the company's payments cover, those refunded aside."""
    ends = [str(p.get("until")) for p in (item or {}).get("payments") or [] if isinstance(p, dict) and not p.get("ended")]
    try:
        return max(date.fromisoformat(x) for x in ends) if ends else None
    except ValueError:
        return None


def active_until(uid: str, region: str, symbol: str, today: date | None = None) -> date | None:
    """The last day of this person's pass for this company, while it runs. None when it can't be read (a plan check never fails a page
    over it)."""
    try:
        end = _until((_row(uid).get("items") or {}).get(_co(region, symbol)))
    except Exception as e:
        print("deck pass not read:", type(e).__name__)
        return None
    return end if end and end >= _today(today) else None


def held(uid: str, today: date | None = None) -> list[dict]:
    """For /me: the companies whose pass runs now: [{"region", "symbol", "name", "until"}]."""
    out = []
    try:
        items = _row(uid).get("items") or {}
    except Exception:
        return []
    for co, item in items.items():
        end = _until(item)
        if end and end >= _today(today):
            r, _, s = co.partition(":")
            out.append({"region": r, "symbol": s, "name": item.get("name") or s, "until": end.isoformat()})
    return sorted(out, key=lambda x: (x["until"], x["symbol"]))


def holding(uid: str, region: str, symbol: str) -> dict | None:
    """held()'s row for one company, or None."""
    return next((x for x in held(uid) if x["region"] == region and x["symbol"] == symbol), None)


def waiting(uid: str) -> list[dict]:
    """For /me: the companies with an order made lately and not settled ({"region", "symbol"}): their page asks once whether it was paid."""
    have = {_co(x["region"], x["symbol"]) for x in held(uid)}
    cos = dict.fromkeys(str(o.get("co")) for o in open_orders(uid) if o.get("co") not in have)
    return [dict(zip(("region", "symbol"), co.split(":", 1))) for co in cos if ":" in co]


def offer() -> dict:
    """What the pages show beside the plans."""
    return {"price": DECK_PASS_INR, "currency": "INR", "days": DAYS}


# ---------- can it be delivered ----------
def check(region: str, symbol: str, name: str) -> dict | None:
    """None when the page, the PDF, the PowerPoint and the Excel model all come from a build that passes; {"preparing", ...} (the 202 body)
    while a first build from what is stored runs; else PassError. The files drawn here are the ones the buyer downloads."""
    from .company_engine import serve
    from .theme_engine import best
    from .theme_engine.store import Store
    who = name or symbol
    store = Store()

    def no(why: str) -> PassError:
        return PassError(f"{who}'s deck isn't on sale: {why} Nothing was charged.", "deck_not_for_sale")

    def good() -> bool:
        cand, _ = best.good_candidate(store, region, symbol, "", None, None, serve.SUBJECT)
        return best.choose([cand] if cand else [])["served"] is not None
    if not good():
        if serve.served_mode(region, symbol) == "last_good":
            raise no("no version of it passes our checks yet.")
        got = serve.v2_file(region, symbol, "pdf", name, store=store)
        if isinstance(got, dict):
            return {**got, "message": f"Checking {who}'s deck: building it from its stored filings before anything is paid."}
        if isinstance(got, serve.Final) and got.code == "figures_not_stored":
            raise no("its figures aren't stored yet.")
        if not isinstance(got, bytes) or not good():
            raise no("its newest version did not pass our checks.")
    made = [isinstance(serve.v2_file(region, symbol, f, name, store=store, last_good=True), bytes) for f in ("pdf", "pptx")]
    made.append(isinstance(serve.v2_workbook(region, symbol, name, store=store, last_good=True), bytes))
    page = serve.v2_web(region, symbol, name, store=store, last_good=True)
    made.append(bool(isinstance(page, dict) and page.get("docspec_web")))
    if not all(made):
        raise no("one of its files couldn't be made just now.")
    return None


# ---------- paying ----------
def create_order(profile: dict, region: str, symbol: str, name: str, client, key_id: str, today: date | None = None) -> dict:
    """A Razorpay order for one company's deck, for this person, and what Checkout needs to open it. The caller has checked it can be sold."""
    uid, co = profile["id"], _co(region, symbol)
    have = active_until(uid, region, symbol, today)
    if have:
        raise PassError(f"You already have {name or symbol}'s deck until {have:%-d %b %Y}.", "deck_pass_held")
    order = one_time.create_order(client, AMOUNT, f"deck-{symbol[:12]}-{uid[:8]}-{int(datetime.now(timezone.utc).timestamp())}",
                                  {"user_id": uid, "kind": KIND, "company": co}, ORDER,
                                  json.dumps({"uid": uid, "region": region, "symbol": symbol, "name": str(name or symbol)[:120], "amount": AMOUNT}, ensure_ascii=False))
    made = {"id": order["id"], "co": co, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    def note(raw):
        row = db.json_value(raw, {})
        return json.dumps({**row, "uid": uid, "orders": [*(row.get("orders") or []), made][-ORDERS_KEPT:]}, ensure_ascii=False)
    db.update_setting(KEY + uid, note)
    return {"order_id": order["id"], "key_id": key_id, "amount": AMOUNT, "currency": "INR", "email": profile.get("email"),
            "name": "StratLab", "description": f"{name or symbol}: full analysis for {DAYS} days", "days": DAYS, **one_time.window(order)}


def _asked(kept: str) -> int:
    """What an order was made for, in paise (its own amount, should the price change since)."""
    return int(db.json_value(kept, {}).get("amount") or 0)


def from_webhook(event: dict, client) -> bool:
    """A signed order.paid / payment.captured event for a company's deck: checked against Razorpay's own order and payment, then granted.
    True when the order was one of these."""
    kept, notes, payment = one_time.webhook(event, client, ORDER, KIND, _asked)
    if kept is None:
        return False
    was = db.json_value(kept, {})
    if payment and was.get("uid") and notes.get("user_id") == was["uid"] and notes.get("company") == _co(was.get("region"), was.get("symbol")):
        _settle(kept, payment["order_id"], payment["id"], client)
    return True


def _settle(kept: str, order_id: str, payment_id: str, client) -> bool:
    """The one way a payment becomes days: Razorpay's own copy of it, as it is now, for this order, the whole amount and not refunded, then
    grant(). True when it is a good payment (granted now or before)."""
    payment = client.payment.fetch(payment_id)
    amount = _asked(kept)
    if not amount or not one_time.paid(payment, order_id, amount) or int(payment.get("amount_refunded") or 0) >= amount:
        return False
    was = db.json_value(kept, {})
    profile = db.find_profile(was.get("uid"))
    if not profile:
        return False
    grant(profile, was["region"], was["symbol"], was.get("name") or was["symbol"], payment)
    return True


def verify(profile: dict, order_id: str, payment_id: str, signature: str, client) -> dict:
    """The page's word that Checkout paid: an order made for this person, Razorpay's signature, then _settle. Idempotent. The company held."""
    kept = db.get_setting(ORDER + str(order_id or ""))
    was = db.json_value(kept, {})
    if not kept or was.get("uid") != profile["id"]:
        raise PassError("That payment isn't for a company's deck started from this account.")
    client.utility.verify_payment_signature({"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": signature})
    if not _settle(kept, order_id, payment_id, client):
        raise PassError("The payment isn't confirmed yet. If money left your account, the deck opens within a few minutes.", "payment_pending")
    return holding(profile["id"], was["region"], was["symbol"]) or {}


def open_orders(uid: str, region: str | None = None, symbol: str | None = None) -> list[dict]:
    """This person's orders of the last ORDER_DAYS not settled yet (a Checkout that was shut leaves one too), newest first."""
    cut = (datetime.now(timezone.utc) - timedelta(days=ORDER_DAYS)).isoformat(timespec="seconds")
    try:
        got = [o for o in _row(uid).get("orders") or [] if isinstance(o, dict) and str(o.get("at")) >= cut]
    except Exception:
        return []
    return [o for o in reversed(got) if region is None or o.get("co") == _co(region, symbol or "")]


def recheck(profile: dict, region: str, symbol: str, client) -> dict | None:
    """Look this person's own recent orders for this company up at Razorpay, for a payment neither the page nor the webhook told us of (a tab
    closed after paying). The company held afterwards, or None."""
    for o in open_orders(profile["id"], region, symbol):
        kept = db.get_setting(ORDER + str(o.get("id")))
        if not kept or db.json_value(kept, {}).get("uid") != profile["id"]:
            continue
        for p in (client.order.payments(o["id"]) or {}).get("items") or []:
            if one_time.paid(p, o["id"], _asked(kept)) and _settle(kept, o["id"], p["id"], client):
                break
    return holding(profile["id"], region, symbol)


def grant(profile: dict, region: str, symbol: str, name: str, payment: dict) -> bool:
    """DAYS days for one good payment, once: from the day it was paid, or after the days already held. False when it was recorded before."""
    uid, co, pid = profile["id"], _co(region, symbol), payment["id"]
    paid_on = datetime.fromtimestamp(int(payment.get("created_at") or datetime.now(timezone.utc).timestamp()), timezone.utc).astimezone(IST).date()
    won: list[str] = []

    def go(raw):
        won.clear()
        row = db.json_value(raw, {})
        items = dict(row.get("items") or {})
        item = dict(items.get(co) or {})
        pays = list(item.get("payments") or [])
        if any(p.get("id") == pid for p in pays):
            return None
        end = _until(item)
        start = max(paid_on, end) if end else paid_on
        until = (start + timedelta(days=DAYS)).isoformat()
        won.append(until)
        items[co] = {"name": name, "payments": [*pays, {"id": pid, "order": payment.get("order_id"), "amount": int(payment["amount"]), "from": start.isoformat(),
                                                        "until": until, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}]}
        orders = [o for o in row.get("orders") or [] if o.get("id") != payment.get("order_id")]
        return json.dumps({**row, "uid": uid, "items": items, "orders": orders}, ensure_ascii=False)
    db.set_setting(PAYMENT + pid, json.dumps({"uid": uid, "co": co}))        # first, so a refund always finds its pass
    db.update_setting(KEY + uid, go)
    until = next((p["until"] for p in ((_row(uid).get("items") or {}).get(co) or {}).get("payments") or [] if p.get("id") == pid), "")
    one_time.invoice(profile, payment, KIND, f"{until}|{symbol}|{region}")            # one invoice and one receipt a payment, however often this runs
    return bool(won)


def downloaded(uid: str, region: str, symbol: str, kind: str, now: datetime | None = None) -> bool:
    """Note the first download of a bought deck's file ("pdf", "pptx", "xlsx") on the payment that covers today: it is no longer refunded because of
    a change of mind. True when noted now. Never raises: a download is never lost to it."""
    co, now = _co(region, symbol), now or datetime.now(timezone.utc)
    today, won = _today(now.astimezone(IST).date()).isoformat(), []
    try:
        if co not in (_row(uid).get("items") or {}):
            return False

        def go(raw):
            won.clear()
            row = db.json_value(raw, {})
            pays = [p for p in ((row.get("items") or {}).get(co) or {}).get("payments") or [] if isinstance(p, dict) and not p.get("ended")]
            p = next((p for p in pays if str(p.get("from")) <= today <= str(p.get("until"))), None)
            if p is None or p.get("downloaded"):
                return None
            p["downloaded"] = {"at": now.isoformat(timespec="seconds"), "file": kind}
            won.append(1)
            return json.dumps(row, ensure_ascii=False)
        db.update_setting(KEY + uid, go)
    except Exception as e:
        print("deck pass: download not noted:", type(e).__name__, str(e)[:100])
    return bool(won)


def refundable(p: dict, today: date | None = None) -> bool:
    """Whether a payment is still refunded on a change of mind: within REFUND_DAYS of paying, nothing downloaded, not refunded already."""
    try:
        paid = datetime.fromisoformat(str(p.get("at"))).astimezone(IST).date()
    except ValueError:
        return False
    kept = p.get("downloaded") and paid.isoformat() >= TERMS_FROM
    return not p.get("ended") and not kept and (_today(today) - paid).days <= REFUND_DAYS


def payment_refundable(uid: str, payment_id: str, today: date | None = None) -> bool:
    """refundable() for one of a person's payments (refunds.answer)."""
    return any(p.get("id") == payment_id and refundable(p, today) for item in (_row(uid).get("items") or {}).values() for p in item.get("payments") or [])


def reversed_payment(payment_id: str) -> bool:
    """A full refund or a lost dispute ends that payment's days. True when the payment was for a company's deck."""
    was = db.json_value(db.get_setting(PAYMENT + str(payment_id or "")), {})
    uid, co = was.get("uid"), was.get("co")
    if not uid:
        return False

    def go(raw):
        row = db.json_value(raw, {})
        item = (row.get("items") or {}).get(co) or {}
        for p in item.get("payments") or []:
            if p.get("id") == payment_id and not p.get("ended"):
                p["ended"] = "refunded"
                return json.dumps(row, ensure_ascii=False)
        return None
    db.update_setting(KEY + uid, go)
    return True


def period_words(period: str | None) -> tuple[str, str]:
    """("TCS", "22 Jan 2027") from an invoice's or a receipt's `period` ("2027-01-22|TCS|IN")."""
    end, symbol = (str(period or "").split("|") + [""])[:2]
    try:
        return symbol, date.fromisoformat(end).strftime("%-d %b %Y")
    except ValueError:
        return symbol, end


# ---------- Admin ----------
def admin_view(today: date | None = None) -> dict:
    """What was sold, newest first (at most ADMIN_ROWS), who bought it and whether it runs, ended or was refunded."""
    rows = []
    for _, raw in db.all_settings_with_prefix(KEY):
        row = db.json_value(raw, {})
        for co, item in (row.get("items") or {}).items() if isinstance(row, dict) else ():
            r, _, s = co.partition(":")
            for p in item.get("payments") or []:
                state = "refunded" if p.get("ended") else "running" if str(p.get("until")) >= _today(today).isoformat() else "ended"
                rows.append({"user_id": row.get("uid"), "region": r, "symbol": s, "name": item.get("name") or s, "payment_id": p.get("id"),
                             "amount": (p.get("amount") or 0) / 100, "paid_at": p.get("at"), "until": p.get("until"), "state": state,
                             "downloaded_at": (p.get("downloaded") or {}).get("at"), "refundable": refundable(p, today)})
    rows.sort(key=lambda x: str(x["paid_at"]), reverse=True)
    count = {k: sum(1 for x in rows if x["state"] == k) for k in ("running", "ended", "refunded")}
    for x in rows[:ADMIN_ROWS]:
        try:
            x["user"] = (db.find_profile(x["user_id"]) or {}).get("email")
        except Exception:
            x["user"] = None
    return {"price": DECK_PASS_INR, "days": DAYS, "sold": len(rows), **count, "rows": rows[:ADMIN_ROWS]}
