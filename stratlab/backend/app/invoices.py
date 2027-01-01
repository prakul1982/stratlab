"""Tax invoices for subscription payments, under India's GST rules, one per payment.

- The seller's details (legal name, address, state, GSTIN, LUT ARN) are set in Admin → Money → Invoices.
- Rupee plan prices include GST, so the 18% is backed out of the amount paid (₹499 is ₹422.88 + ₹76.12 GST). In India
  it is split CGST 9% + SGST 9% when the buyer is in the seller's state (or hasn't given a state: the seller's location
  is then the place of supply), and IGST 18% otherwise.
- A buyer outside India (a card issued abroad, or a billing country other than India) is an export of services:
  zero-rated under a Letter of Undertaking when an LUT ARN is set, otherwise IGST 18% is shown as included.
- A seller without a GSTIN issues a plain invoice that says it isn't registered under GST.
- Numbers run in one series per Indian financial year: SL/2026-27/0001.
Not tax advice: the rules above are the standard ones; the owner's accountant should confirm them."""
import base64
import hashlib
import json
import re
import threading
from datetime import datetime, timedelta, timezone

from . import db
from .titles import page_title

SELLER = "invoice:seller"
IST = timezone(timedelta(hours=5, minutes=30))
_lock = threading.Lock()

STATES = {  # GST state codes
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
    "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}
SAC = "998431"     # online information and database access or retrieval services
FIELDS = ("legal_name", "address", "state", "gstin", "pan", "lut_arn", "email", "prefix")


def _read(key: str, default=None):
    """A stored JSON value, `default` when it is missing or damaged. A database error is raised: where a number is at
    stake (make), a blip must not read as "nothing there"."""
    raw = db.get_setting(key)
    try:
        return json.loads(raw) if raw else default
    except ValueError:
        return default


def _get(key: str, default=None):
    try:
        return _read(key, default)
    except Exception:
        return default


def seller() -> dict:
    s = _get(SELLER, {}) or {}
    return {f: (s.get(f) or "") for f in FIELDS} | {"prefix": s.get("prefix") or "SL"}


# a GSTIN is not required: a supplier below the registration threshold has none, and its invoices say it isn't registered under
# GST (the owner's firm, 5 Nov); with one, invoices carry GST
REQUIRED = (("legal_name", "legal name"), ("address", "address"), ("state", "state"))


def readiness() -> dict:
    """What the invoices will say about the seller, from what is filled in (R7M-001). With no GSTIN every invoice is a
    plain one that says the supplier isn't registered under GST, so the pages that talk about GST must not promise one.
    `missing`: the required details still empty; `gst`: invoices carry GST (a GSTIN is set)."""
    s = seller()
    missing = [label for k, label in REQUIRED if not s[k]]
    return {"complete": not missing, "missing": missing, "gst": bool(s["gstin"])}


_gst_cache: list = [None, False]   # (when read, the answer)
GST_TTL = 30.0


def forget_gst() -> None:
    _gst_cache[0] = None


def gst_registered() -> bool:
    """Whether invoices carry GST (a GSTIN is set), kept for half a minute: the public price list asks on every visit."""
    import time
    if _gst_cache[0] is not None and time.monotonic() - _gst_cache[0] < GST_TTL:
        return bool(_gst_cache[1])
    got = readiness()["gst"]
    _gst_cache[:] = [time.monotonic(), got]
    return got


def save_seller(data: dict) -> dict:
    import re
    out = {f: str(data.get(f) or "").strip()[:400] for f in FIELDS}
    out["gstin"] = out["gstin"].upper()
    if out["gstin"] and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", out["gstin"]):
        raise ValueError("That GSTIN doesn't look right: 15 characters, like 27ABCDE1234F1Z5.")
    if out["state"] and out["state"] not in STATES:
        raise ValueError("Pick the state from the list.")
    if out["gstin"] and out["state"] and out["gstin"][:2] != out["state"]:
        raise ValueError(f"The GSTIN starts with {out['gstin'][:2]}, which is {STATES.get(out['gstin'][:2], 'another state')}, not the state chosen.")
    out["prefix"] = re.sub(r"[^A-Z0-9]", "", out["prefix"].upper())[:6] or "SL"
    db.set_setting(SELLER, json.dumps(out))
    _gst_cache[0] = None
    return seller()


def fy(d: datetime) -> str:
    """The Indian financial year of a date, as on invoices: 2026-27."""
    d = d.astimezone(IST)
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def _paise(v) -> float:
    """Rupees rounded to the paisa, halves up (as on a bill), without float drift: 380.595 is 380.60."""
    from decimal import ROUND_HALF_UP, Decimal
    return float(Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def backed_out(total: float) -> tuple[float, float]:
    """(taxable value, GST) inside a GST-inclusive price at 18%: ₹499 is ₹422.88 + ₹76.12. The two always add up to
    the price, to the paisa."""
    taxable = _paise(total / 1.18)
    return taxable, _paise(total - taxable)


def tax_lines(total: float, s: dict, buyer: dict) -> tuple[list[dict], str, str]:
    """(tax lines, the kind of supply, the note printed on the invoice) for a tax-inclusive total."""
    export = buyer.get("country", "IN") != "IN"
    if not s.get("gstin"):
        return [], "Unregistered", "The supplier is not registered under GST, so no GST is charged."
    if export and s.get("lut_arn"):
        return ([{"name": "IGST 0%", "rate": 0, "amount": 0.0}], "Export (zero-rated)",
                f"Supply meant for export under LUT without payment of IGST (LUT ARN {s['lut_arn']}).")
    taxable, gst = backed_out(total)
    if export or (buyer.get("state") and buyer["state"] != s.get("state")):
        return ([{"name": "IGST 18%", "rate": 18, "amount": gst}], "Export (IGST paid)" if export else "Inter-state",
                "IGST included in the price." if not export else "Export of services with payment of IGST (included in the price).")
    cgst = _paise(gst / 2)
    return ([{"name": "CGST 9%", "rate": 9, "amount": cgst}, {"name": "SGST 9%", "rate": 9, "amount": round(gst - cgst, 2)}],
            "Intra-state", "GST included in the price.")


PENDING_FOR = 120      # seconds a payment's claim may wait for its number before another attempt takes it over


class InvoiceBusy(RuntimeError):
    """Another request is issuing this payment's invoice right now; the caller tries again later."""


def _body(payment: dict, user: dict, plan: str, period: str) -> dict:
    """Everything on a payment's invoice but its number, from the seller's and buyer's details (read so that an error
    is raised, never taken for "not set": a blip must not drop the buyer's GSTIN from an invoice that can't be redone)."""
    pid = payment["id"]
    _read(SELLER)            # a database error is raised here, not taken for an empty seller by seller() below
    s = seller()
    at = datetime.fromtimestamp(int(payment.get("created_at") or datetime.now(timezone.utc).timestamp()), timezone.utc)
    billing = _read(f"billing:{user['id']}", {}) or {}
    country = billing.get("country") or ("XX" if payment.get("international") else "IN")
    if country == "IN" and payment.get("international") and not billing.get("gstin") and not billing.get("state"):
        country = "XX"       # the form pre-fills India: a payer abroad with no GSTIN or state isn't a domestic buyer
    buyer = {"name": billing.get("name") or user.get("email") or "", "email": user.get("email") or payment.get("email") or "",
             "address": billing.get("address") or "", "state": billing.get("state") or "", "country": country,
             "gstin": billing.get("gstin") or ""}
    currency = payment.get("currency") or "INR"
    total = round((payment.get("amount") or 0) / 100, 2)
    lines, supply, note = tax_lines(total, s, buyer)
    tax = round(sum(x["amount"] for x in lines), 2)
    return {"fy": fy(at), "date": at.astimezone(IST).date().isoformat(), "paid_at": at.isoformat(timespec="seconds"), "payment_id": pid,
            "user_id": user["id"], "kind": plan if plan in ("tax_pass", "deck_pass") else "plan", "seller": s, "buyer": buyer, "supply": supply, "note": note, "currency": currency,
            "item": {"description": (f"StratLab tax pass, tax tools until {_day_words(period)}, one-time" if plan == "tax_pass" else
                                     _deck_words(period) if plan == "deck_pass" else
                                     f"StratLab {plan.title()} plan, " + ({"month_once": "one month, one-time", "year_once": "one year, one-time"}.get(period)
                                                                         or f"{'yearly' if period == 'year' else 'monthly'} subscription")),
                     "sac": SAC, "taxable": round(total - tax, 2)},
            "taxes": lines, "total": total,
            "place_of_supply": "Outside India" if country != "IN" else STATES.get(buyer["state"] or s.get("state"), "India")}


def bought(inv: dict) -> str:
    """What an invoice was for: "tax_pass", "deck_pass", "basic", "pro", or "other" (an invoice from before its plan was written on it)."""
    kind = str(inv.get("kind") or "plan")
    if kind != "plan":
        return kind
    m = re.match(r"StratLab (Basic|Pro) plan", str((inv.get("item") or {}).get("description") or ""), re.I)
    return m.group(1).lower() if m else "other"


def _deck_words(period: str) -> str:
    """follow211: what one company's deck was bought for (its `period` is "2027-01-22|TCS|IN")."""
    from .deck_pass import period_words
    symbol, until = period_words(period)
    return f"StratLab company deck, {symbol}: full analysis until {until}, one-time"


def _day_words(iso: str) -> str:
    """pass146: "31 Oct 2027" for a tax pass's end (its `period` is the day it runs to)."""
    try:
        return datetime.fromisoformat(str(iso)).strftime("%-d %b %Y")
    except ValueError:
        return str(iso)


def _store(inv: dict) -> None:
    """The lists, then the record last: a payment whose number has no record yet is finished by its next call."""
    _append(f"invoices:{inv['user_id']}", inv["number"])
    _append(f"invoices:fy:{inv['fy']}", inv["number"])
    db.set_setting(f"invoice:{inv['number']}", json.dumps(inv))


def _issued(number: str, payment: dict, user: dict, plan: str, period: str) -> dict:
    """The invoice of a payment that has its number: its record, or (a call that stopped after taking the number)
    the record made again under the same number."""
    got = _read(f"invoice:{number}")
    if got:
        return got
    inv = {"number": number, **_body(payment, user, plan, period)}
    _store(inv)
    return inv


def make(payment: dict, user: dict, plan: str, period: str) -> dict:
    """The invoice for one payment, created once (a second call for the same payment returns the first). The payment's
    claim, the number and the lists are compare-and-set writes, so two servers never share or overwrite one. The claim
    comes first and the number only after it is won, so a lost race for the claim takes no number. The claim holds the
    number once it is filled in; a call that stops after that is finished by the next one, under that number.
    Gaps are still possible, and rare: a number the counter gave out is not used when the call then fails before the
    claim holds it (the fill's write fails, the process stops, or a call slower than PENDING_FOR finds its claim taken
    over). Such a number is logged ("invoice number skipped") and not reused, so the series stays in date order; the
    owner reports it as unused in the GST return."""
    import time
    import uuid
    pid = payment["id"]
    key = f"invoice-of:{pid}"
    with _lock:
        have = _read(key)
        if isinstance(have, str):
            return _issued(have, payment, user, plan, period)
        body = _body(payment, user, plan, period)          # every read that can fail comes before the claim
        mine = {"pending": uuid.uuid4().hex, "at": time.time()}

        def claim(raw):
            if raw:
                try:
                    cur = json.loads(raw)
                except ValueError:
                    cur = None
                if isinstance(cur, str) or (isinstance(cur, dict) and time.time() - float(cur.get("at") or 0) <= PENDING_FOR):
                    return None                            # numbered, or another request is on it
            return json.dumps(mine)
        got = json.loads(db.update_setting(key, claim))
        if isinstance(got, str):                           # another server issued this payment's invoice first
            return _issued(got, payment, user, plan, period)
        if got != mine:
            raise InvoiceBusy(f"invoice for {pid} is being issued")
        number = None
        try:
            year = body["fy"]
            n = json.loads(db.update_setting(f"invoice:counter:{year}", lambda raw: json.dumps(int(json.loads(raw) if raw else 0) + 1)))
            number = f"{body['seller']['prefix']}/{year}/{n:04d}"

            def fill(raw):
                return json.dumps(number) if raw and json.loads(raw) == mine else None
            filled = db.update_setting(key, fill)
            if not filled or json.loads(filled) != number:       # taken over while this call was slow: the number is let go
                raise InvoiceBusy(f"invoice for {pid} was taken over")
        except BaseException:
            try:       # no number is held in the claim: let it go so a retry can take it (a claim holding the number stays)
                left = db.update_setting(key, lambda raw: db.REMOVE if raw and json.loads(raw) == mine else None)
                if number and not (left and json.loads(left) == number):
                    print(f"invoice number skipped: {number} (payment {pid})")
            except Exception as e:
                print("invoice claim release failed:", str(e)[:160], "number:", number)
            raise
        inv = {"number": number, **body}
        _store(inv)
        return inv


def _append(key: str, number: str) -> None:
    def add(raw):
        have = json.loads(raw) if raw else []
        return None if number in have else json.dumps(have + [number])
    db.update_setting(key, add)


def get(number: str) -> dict | None:
    return _get(f"invoice:{number}")


def of_user(uid: str) -> list[dict]:
    """Only invoices billed to `uid`, whatever their list holds."""
    return [i for i in (get(n) for n in reversed(_get(f"invoices:{uid}", []) or [])) if i and i.get("user_id") == uid]


def of_year(year: str) -> list[dict]:
    return [i for i in (get(n) for n in _get(f"invoices:fy:{year}", []) or []) if i]


def save_billing(uid: str, data: dict) -> dict:
    """The buyer's billing details for future invoices (name, address, state, GSTIN for a business, country)."""
    import re
    out = {k: str(data.get(k) or "").strip()[:300] for k in ("name", "address", "state", "gstin", "country")}
    out["country"] = (out["country"] or "IN").upper()[:2]
    out["gstin"] = out["gstin"].upper()
    if out["country"] != "IN":
        out["state"] = out["gstin"] = ""         # a state and a GSTIN are India's: none kept (or checked) for another country
    if out["gstin"] and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", out["gstin"]):
        raise ValueError("That GSTIN doesn't look right: 15 characters, like 27ABCDE1234F1Z5.")
    if out["country"] == "IN" and out["state"] and out["state"] not in STATES:
        raise ValueError("Pick your state from the list.")
    if out["country"] == "IN" and out["gstin"]:
        if not out["state"]:
            out["state"] = out["gstin"][:2]
        elif out["gstin"][:2] != out["state"]:
            raise ValueError(f"The GSTIN starts with {out['gstin'][:2]}, which is {STATES.get(out['gstin'][:2], 'another state')}, not the state chosen.")
    db.set_setting(f"billing:{uid}", json.dumps(out))
    return out


def billing_of(uid: str) -> dict:
    return _get(f"billing:{uid}", {}) or {}


PRINT_JS = 'document.getElementById("print").onclick=function(){print()};'
PRINT_HASH = base64.b64encode(hashlib.sha256(PRINT_JS.encode()).digest()).decode()
CSP = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{PRINT_HASH}'"


def html(inv: dict) -> str:
    """The invoice as a printable page (the browser's Print → Save as PDF gives the PDF)."""
    from html import escape as e
    s, b = inv["seller"], inv["buyer"]
    sym = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(inv["currency"], inv["currency"] + " ")
    money = lambda v: f"{sym}{v:,.2f}"  # noqa: E731
    title = "Tax invoice" if s.get("gstin") else "Invoice"
    rows = "".join(f"<tr><td>{e(t['name'])}</td><td class=n>{money(t['amount'])}</td></tr>" for t in inv["taxes"])
    # opened under the site's own origin: no script may run but the print button's own (a second guard after escaping)
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>{e(page_title(f"{title} {inv['number']}"))}</title>
<style>body{{font:14px/1.5 'IBM Plex Sans',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1D1B17;background:#F5F1E8;max-width:760px;margin:32px auto;padding:0 16px}}
h1{{font:600 26px/1.2 Fraunces,Georgia,serif;margin:0 0 4px}}h3{{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#5C574D;margin:16px 0 4px}}
button{{font:600 14px inherit;background:#1F4FB5;color:#fff;border:0;border-radius:10px;padding:10px 18px;cursor:pointer;margin-bottom:16px}}
table{{width:100%;border-collapse:collapse;margin:12px 0}}td,th{{padding:8px;border-bottom:1px solid #E2DAC8;text-align:left}}
.n{{text-align:right}}.cols{{display:flex;gap:32px;flex-wrap:wrap}}.cols div{{flex:1;min-width:240px}}small{{color:#5C574D}}
@media print{{button{{display:none}}body{{background:#fff}}}}</style></head><body>
<button id="print">Print or save as PDF</button><script>{PRINT_JS}</script>
<h1>{e(title)}</h1><div>No. <b>{e(inv['number'])}</b> · Date {e(inv['date'])} · Payment {e(inv['payment_id'])}</div>
<div class=cols><div><h3>From</h3><b>{e(s.get('legal_name') or 'StratLab')}</b><br>{e(s.get('address') or '')}<br>
{('State: ' + e(STATES.get(s.get('state'), '')) + ' (' + e(s.get('state')) + ')<br>') if s.get('state') else ''}
{('GSTIN: ' + e(s['gstin']) + '<br>') if s.get('gstin') else ''}{('PAN: ' + e(s['pan']) + '<br>') if s.get('pan') else ''}{e(s.get('email') or '')}</div>
<div><h3>To</h3><b>{e(b.get('name') or '')}</b><br>{e(b.get('address') or '')}<br>{e(b.get('email') or '')}<br>
{('GSTIN: ' + e(b['gstin']) + '<br>') if b.get('gstin') else ''}Place of supply: {e(inv['place_of_supply'])}</div></div>
<table><tr><th>Description</th><th>SAC</th><th class=n>Taxable value</th></tr>
<tr><td>{e(inv['item']['description'])}</td><td>{e(inv['item']['sac'])}</td><td class=n>{money(inv['item']['taxable'])}</td></tr></table>
<table>{rows}<tr><th>Total ({e(inv['currency'])})</th><th class=n>{money(inv['total'])}</th></tr></table>
<p><small>{e(inv['note'])} Supply: {e(inv['supply'])}.</small></p></body></html>"""
