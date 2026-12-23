"""follow211 (owner, 23 Dec: "can do for 99"): one company's deck for one payment, no plan.

What it buys: that one company's full analysis (the page, the PDF, the PowerPoint and the Excel model) for DAYS days, GST included, rebuilt
with its new filings in that time, for someone whose plan doesn't make it: Free, or a month's decks used up. Nothing renews.

How it is paid, as the tax pass is (one_time.py): a Razorpay order made when the person presses the button, its amount set here. The signed
webhook is the only thing that grants it: the page's own word after Checkout grants nothing, it only asks whether the pass is on. The
payment is read again from Razorpay, must be captured, whole and for the company the order was made for; granting twice is harmless (a
payment is recorded once, atomically). A full refund or a lost dispute ends that payment's days.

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
KIND = "deck_pass"
KEY = "deckpass:u:"                         # deckpass:u:<uid> = {"uid", "items": {"IN:TCS": {"name", "payments": [{"id", "order", "at", "from", "until", "ended"?}]}}}
ORDER = "deckpass:order:"                   # deckpass:order:<order id> = {"uid", "region", "symbol", "name", "amount"}
PAYMENT = "deckpass:payment:"               # deckpass:payment:<payment id> = {"uid", "co"} (a refund or dispute finds its pass)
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
    return {"order_id": order["id"], "key_id": key_id, "amount": AMOUNT, "currency": "INR", "email": profile.get("email"),
            "name": "StratLab", "description": f"{name or symbol}: full analysis for {DAYS} days", "days": DAYS}


def from_webhook(event: dict, client) -> bool:
    """A signed order.paid / payment.captured event for a company's deck: checked against Razorpay's own order and payment, then granted.
    True when the order was one of these."""
    asked = lambda raw: int(db.json_value(raw, {}).get("amount") or 0)      # noqa: E731  (what this order was made for, should the price change since)
    kept, notes, payment = one_time.webhook(event, client, ORDER, KIND, asked, states=("captured",))
    if kept is None:
        return False
    was, amount = db.json_value(kept, {}), asked(kept)
    uid, region, symbol = was.get("uid"), was.get("region"), was.get("symbol")
    if not payment or not uid or notes.get("user_id") != uid or notes.get("company") != _co(region, symbol):
        return True
    payment = client.payment.fetch(payment["id"])          # as it is now: an event handled late may be about a payment refunded since
    if not one_time.paid(payment, payment.get("order_id"), amount, ("captured",)) or int(payment.get("amount_refunded") or 0) >= amount:
        return True
    if db.get_setting(ORDER + str(payment["order_id"])) != kept:
        return True
    profile = db.find_profile(uid)
    if profile:
        grant(profile, region, symbol, was.get("name") or symbol, payment)
    return True


def grant(profile: dict, region: str, symbol: str, name: str, payment: dict) -> bool:
    """DAYS days for one captured payment, once: from the day it was paid, or after the days already held. False when it was recorded before."""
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
        return json.dumps({**row, "uid": uid, "items": items}, ensure_ascii=False)
    db.set_setting(PAYMENT + pid, json.dumps({"uid": uid, "co": co}))        # first, so a refund always finds its pass
    db.update_setting(KEY + uid, go)
    until = next((p["until"] for p in ((_row(uid).get("items") or {}).get(co) or {}).get("payments") or [] if p.get("id") == pid), "")
    one_time.invoice(profile, payment, KIND, f"{until}|{symbol}|{region}")            # one invoice and one receipt a payment, however often this runs
    return bool(won)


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
                             "amount": (p.get("amount") or 0) / 100, "paid_at": p.get("at"), "until": p.get("until"), "state": state})
    rows.sort(key=lambda x: str(x["paid_at"]), reverse=True)
    count = {k: sum(1 for x in rows if x["state"] == k) for k in ("running", "ended", "refunded")}
    for x in rows[:ADMIN_ROWS]:
        try:
            x["user"] = (db.find_profile(x["user_id"]) or {}).get("email")
        except Exception:
            x["user"] = None
    return {"price": DECK_PASS_INR, "days": DAYS, "sold": len(rows), **count, "rows": rows[:ADMIN_ROWS]}
