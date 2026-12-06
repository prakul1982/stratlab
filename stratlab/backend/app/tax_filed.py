"""Last year's filed return, and the tax statements, read for the tax report (tax106).

Three kinds of file, each read in memory and dropped: nothing of the file is kept, only the figures the user confirms.

1. The ITR JSON of a filed return (ITR-2 or ITR-3; incometax.gov.in: e-File, Income Tax Returns, View Filed Returns,
   Download JSON). Read from it:
   - Schedule CFL, the losses carried forward: for each earlier assessment year the loss brought into this return by
     kind (short-term and long-term capital loss, speculative and non-speculative business loss, house property loss),
     the total set off in this return (row "AdjTotBFLossInBFLA", shared out oldest year first, as the utility does),
     and this year's own loss ("CurrentAYloss"). What is left after this return, by the year each arose, carries into
     the next year, until the year it expires: 8 assessment years after the one it arose in (section 72, 74; house
     property section 71B), speculative 4 (section 73(4)).
   - The filing date and due date, and the section filed under: a loss of the return's own year carries forward only
     when the return was filed by its due date (section 80; house property loss is the exception, section 71B). A late
     return's own loss is left out unless the user says otherwise (a delay condoned under section 119(2)(b)).
   - The taxes paid: the challans of Schedule IT (BSR code, date, serial number, amount; by 31 March of the year advance
     tax, later self-assessment tax), the TDS and TCS lines (Schedules TDS1, TDS2, TDS3, TCS: deductor or collector,
     TAN, section, amount claimed this year), and the totals of Part B-TTI's "TaxesPaid" to check them against.
   The ITR schemas differ by year and form: field names are matched by pattern (LossCFFromPrev<n>YearFromAY,
   LossCFFromPrevYrToAY, TotalSTCGPTILossCF, BusLossOthThanSpecLossCF, LossFrmSpecBusCF, DateDep, Amt, TaxClaimed...),
   anything else is ignored, and a file that isn't an ITR JSON gets a clear message.
2. The AIS JSON (Services, Annual Information Statement, Download, JSON): its TDS and TCS entries (an information code
   such as TDS-194A with the tax deducted) and "Payment of taxes" entries (advance or self-assessment tax, with a date).
   Only entries whose fields say plainly what they are are read; the rest are counted and left for the user to type.
3. Form 26AS as text (TRACES: View Tax Credit, View As Text, Export as Text; the ZIP's password is the date of birth,
   DDMMYYYY): the TDS and TCS parts, one line per deductor and section, and the old layout's Part C (tax paid other than
   TDS, minor head 100 advance tax, 300 self-assessment tax). Only bookings with status F (final) or P (provisional)
   count; others are named.

What is confirmed is kept per user (taxfiled:<uid> for the returns' losses; the taxes paid go to the year's figures in
money_advance_tax), seen only by them, in "Delete my data" and the data export. Facts and arithmetic on the user's own
figures; not tax advice."""
import json
import math
import re
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from . import tax_pass  # noqa: E402  (pass146: the tax pass unlocks the tax features)
from . import db, tax_due
from .family import person_profile      # rel106: a member selected in the switcher keeps their own filed returns, never the owner's
from .tax_lots import fy_label, money

KEY = "taxfiled:"                 # taxfiled:<uid> = {"returns": {"2024": {fy, form, filed_on, due, late, losses: [...]}}}
MAX_FILE = 5 * 1024 * 1024
MAX_RETURNS = 12
MAX_LOSSES = 80
KINDS = ("st", "lt", "speculative", "business", "house", "specified", "horse")
USED = ("st", "lt", "speculative", "business")         # the kinds the tax report sets off
KIND_NAMES = {"st": "Short-term capital loss", "lt": "Long-term capital loss", "speculative": "Speculative business loss (intraday)",
              "business": "Non-speculative business loss (F&O, commodity, currency)", "house": "House property loss",
              "specified": "Specified business loss (section 35AD)", "horse": "Loss from owning race horses"}
CF_LIMIT = {"st": 8, "lt": 8, "business": 8, "house": 8, "speculative": 4, "horse": 4, "specified": None}
SECTIONS = {11: "139(1), by the due date", 12: "139(4), belated", 13: "142(1)", 14: "148", 16: "153C", 17: "139(5), revised",
            18: "139(9)", 20: "119(2)(b), delay condoned", 21: "139(8A), updated"}
PORTAL_ITR = "incometax.gov.in: e-File → Income Tax Returns → View Filed Returns → pick the year → Download JSON"
NOT_ADVICE = "Read from your file as it is; check each figure against the return, then confirm. Not tax advice; check with a CA."
TAN = re.compile(r"^[A-Z]{4}\d{5}[A-Z]$")


class FiledError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


# ---------- small readers ----------
def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        t = v.replace(",", "").replace("₹", "").strip()
        if re.fullmatch(r"-?\d+(\.\d+)?", t):
            return float(t)
    return None


def _day(v) -> str | None:
    """A date as YYYY-MM-DD from the forms files use: 2025-07-28, 28/07/2025, 28-07-2025, 28-Jul-2025."""
    if not isinstance(v, str):
        return None
    t = v.strip()[:20]
    for rx, fmt in ((r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d"), (r"\d{2}/\d{2}/\d{4}", "%d/%m/%Y"), (r"\d{2}-\d{2}-\d{4}", "%d-%m-%Y"),
                    (r"\d{1,2}-[A-Za-z]{3}-\d{4}", "%d-%b-%Y"), (r"\d{1,2} [A-Za-z]{3} \d{4}", "%d %b %Y")):
        m = re.match(rx, t)
        if m:
            try:
                return datetime.strptime(m.group(0), fmt).date().isoformat()
            except ValueError:
                return None
    return None


def _norm(k) -> str:
    return re.sub(r"[^a-z0-9]", "", str(k).lower())


def _load(data: bytes, what: str):
    if not data:
        raise FiledError("empty", "That file is empty.")
    if len(data) > MAX_FILE:
        raise FiledError("too_big", "That file is larger than 5 MB. A return or AIS JSON is much smaller; check it's the right file.")
    if data[:4] == b"PK\x03\x04":
        raise FiledError("zip", f"That's a ZIP file. {what}")
    if data[:5] == b"%PDF-":
        raise FiledError("pdf", f"That's a PDF. {what}")
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        raise FiledError("not_json", f"This file isn't a JSON file. {what}") from None


def _dicts(doc):
    """Every object in the document, in file order, without recursion (a deeply nested file can't run out of stack)."""
    stack = [doc]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            yield n
            stack.extend(reversed([v for v in n.values() if isinstance(v, (dict, list))]))
        elif isinstance(n, list):
            stack.extend(reversed([v for v in n if isinstance(v, (dict, list))]))


def _find_key(doc, rx: re.Pattern):
    """(key, value) of the first key matching rx anywhere in the document."""
    for d in _dicts(doc):
        for k, v in d.items():
            if rx.search(str(k)):
                return k, v
    return None, None


def _leaves(d: dict, depth: int = 2) -> dict[str, object]:
    """A record's plain values with their normalised keys, down `depth` levels of objects (not through lists)."""
    out: dict[str, object] = {}
    stack = [(d, 0)]
    while stack:
        n, lvl = stack.pop()
        for k, v in n.items():
            if isinstance(v, dict):
                if lvl + 1 < depth:
                    stack.append((v, lvl + 1))
            elif not isinstance(v, list):
                out.setdefault(_norm(k), v)
    return out


# ---------- the ITR JSON ----------
def _form(doc) -> tuple[str | None, dict | None]:
    """("ITR-2", the return's body) from {"ITR": {"ITR2": {...}}}, {"ITR2": {...}} or a body with Form_ITR2."""
    tops = [doc] + ([doc["ITR"]] if isinstance(doc, dict) and isinstance(doc.get("ITR"), dict) else [])
    for t in tops:
        if not isinstance(t, dict):
            continue
        for k, v in t.items():
            m = re.fullmatch(r"(?i)ITR-?([1-7])", str(k))
            if m and isinstance(v, dict):
                return f"ITR-{m.group(1)}", v
        for k in t:
            m = re.fullmatch(r"(?i)Form_ITR-?([1-7])", str(k))
            if m:
                return f"ITR-{m.group(1)}", t
    return None, None


def _ay(body: dict) -> int | None:
    """The assessment year's first year (2025 for AY 2025-26) from Form_ITRn's AssessmentYear ("2025", "2025-26")."""
    for d in _dicts(body):
        for k, v in d.items():
            n = _norm(k)
            if n in ("assessmentyear", "assmentyear", "ay"):
                s = str(v).strip()
                m = re.fullmatch(r"(20\d\d)(?:\s*[-–/]\s*(?:20)?(\d\d))?", s)
                if m and (not m.group(2) or int(m.group(2)) == (int(m.group(1)) + 1) % 100):
                    return int(m.group(1))
    return None


def _cfl_kind(key: str) -> str | None:
    n = _norm(key)
    if "date" in n:
        return None
    if re.search(r"(^|total)hp|hpptiloss|houseprop", n):
        return "house"
    if "oththanspec" in n or "otherthanspec" in n:
        return "business"
    if "specifiedbus" in n or "35ad" in n:
        return "specified"
    if "specbus" in n or "speculative" in n:
        return "speculative"
    if "busloss" in n or "businessloss" in n:
        return "business"
    if "stcg" in n or "shortterm" in n:
        return "st"
    if "ltcg" in n or "longterm" in n:
        return "lt"
    if "racehorse" in n:
        return "horse"
    return None


def _amounts(row) -> tuple[dict[str, float], str | None]:
    """({kind: amount}, the date of filing) of one Schedule CFL row, whatever object it is wrapped in."""
    got: dict[str, float] = {}
    filed = None
    if not isinstance(row, dict):
        return got, filed
    for k, v in _leaves(row, 3).items():
        if "dateoffiling" in k or k == "filingdate":
            filed = _day(v) or filed
            continue
        kind = _cfl_kind(k)
        x = _num(v)
        if kind and x is not None and x > 0:
            got[kind] = got.get(kind, 0.0) + x
    return got, filed


YEAR_ROW = re.compile(r"(?i)^LossCFFromPrev(?:(\d{1,2})(?:st|nd|rd|th))?(?:Yr|Year)s?(?:To|From)AY$")


def read_cfl(cfl: dict, ay: int, late: bool) -> tuple[list[dict], list[str]]:
    """Schedule CFL as rows: for each earlier year and kind, the loss brought into this return, the share of this
    return's set-off (oldest first), what is left and until when it can be used; and this year's own loss. ay: the
    return's assessment year's first year. late: the return was filed after its due date (section 80)."""
    fy_r = ay - 1
    years: dict[int, tuple[dict, str | None]] = {}
    adj, cur, total = {}, {}, {}
    for k, v in cfl.items():
        m = YEAR_ROW.match(str(k))
        n = _norm(k)
        if m:
            years[int(m.group(1) or 1)] = _amounts(v)
        elif "bfla" in n or n.startswith("adj"):
            adj = _amounts(v)[0]
        elif "currentay" in n or "currentyear" in n:
            cur = _amounts(v)[0]
        elif "totallosscf" in n or "totallosscarr" in n:
            total = _amounts(v)[0]
    rows, notes = [], []
    left_adj = dict(adj)
    for back in sorted(years, reverse=True):              # oldest first
        got, filed = years[back]
        f = fy_r - back                                   # the financial year it arose in
        for kind, amt in sorted(got.items()):
            use = min(amt, left_adj.get(kind, 0.0))
            left_adj[kind] = left_adj.get(kind, 0.0) - use
            limit = CF_LIMIT[kind]
            expired = limit is not None and fy_r + 1 > f + limit
            rows.append({"fy": f, "ay": f + 1, "kind": kind, "brought": round(amt, 2), "used": round(use, 2), "left": round(amt - use, 2),
                         "until_fy": None if limit is None else f + limit, "expired": expired, "current": False, "allowed": True,
                         "filed_on": filed, "keep": round(amt - use, 2) if not expired else 0.0})
    for kind, amt in sorted(cur.items()):
        limit = CF_LIMIT[kind]
        allowed = not late or kind == "house"
        rows.append({"fy": fy_r, "ay": ay, "kind": kind, "brought": 0.0, "used": 0.0, "left": round(amt, 2),
                     "until_fy": None if limit is None else fy_r + limit, "expired": False, "current": True, "allowed": allowed,
                     "filed_on": None, "keep": round(amt, 2) if allowed else 0.0})
    for kind, a in left_adj.items():
        if a > 1:
            notes.append(f"{money(a)} of {KIND_NAMES[kind].lower()} set off in this return is more than the earlier years' rows "
                         "show; check Schedule CFL.")
    for kind, t in total.items():
        mine = sum(r["left"] for r in rows if r["kind"] == kind)
        if abs(mine - t) > 1:
            notes.append(f"The return's total {KIND_NAMES[kind].lower()} carried forward is {money(t)}, but its rows add up to "
                         f"{money(mine)}; check the rows below against Schedule CFL.")
    if any(r["expired"] and r["left"] > 0.5 for r in rows):
        notes.append("A loss whose last year was this return's year can't be carried any further: it is shown, but not used.")
    return rows, notes


def _tds_records(body: dict, schedule: re.Pattern) -> list[dict]:
    """The deductor or collector records under the schedules whose key matches: a record is an object with a TAN and a
    claimed amount on itself or one object down (TaxDeductCreditDtls), so a schedule's own total is never one."""
    out = []
    for d in _dicts(body):
        for k, v in d.items():
            if not schedule.search(str(k)) or not isinstance(v, (dict, list)):
                continue
            for r in _dicts(v):
                lv = _leaves(r, 3)
                tan = next((str(x).strip().upper() for kk, x in lv.items() if "tan" in kk and isinstance(x, str) and TAN.match(x.strip().upper())), None)
                if not tan:
                    continue
                out.append({"rec": r, "lv": lv, "tan": tan})
    seen, uniq = set(), []
    for x in out:
        if id(x["rec"]) not in seen:
            seen.add(id(x["rec"]))
            uniq.append(x)
    # a record inside another kept record (the deductor's details object) isn't one of its own
    kept = []
    for x in uniq:
        inner = any(y is not x and any(z is x["rec"] for z in _dicts(y["rec"])) for y in uniq)
        if not inner:
            kept.append(x)
    return kept


TDS_AMOUNT = ("taxclaimedownhands", "taxclaimedthisyear", "claimoutoftottdsonamtpaid", "amtclaimedthisyear", "tdsclaimedthisyear",
              "totaltdssal", "totaltdsonoththansals", "taxdeductedownhands", "tottdsonamtpaid", "tdsdeducted", "taxdeducted")
TCS_AMOUNT = ("amttcsclaimedthisyear", "tcsclaimedthisyear", "amtclaimedthisyear", "taxclaimedownhands", "totaltcs", "tcscollected", "taxcollected")
NAME_HINT = ("deductorname", "collectorname", "employerordeductororcollectername", "nameofdeductor", "nameofcollector", "name")


def _record_line(x: dict, kind: str, section: str = "") -> dict | None:
    lv = x["lv"]
    keys = TDS_AMOUNT if kind == "TDS" else TCS_AMOUNT
    amt = next((v for k in keys for v in [_num(lv.get(k))] if v is not None and v > 0), None)
    if amt is None:
        return None
    sec = section
    for k, v in lv.items():
        if "section" in k and isinstance(v, str) and v.strip():
            s = re.sub(r"[^0-9A-Za-z]", "", v).upper()
            sec = ("1" + s) if re.fullmatch(r"9\d[A-Z]{0,4}", s) else s[:12]
            break
    who = next((str(lv[k]).strip()[:80] for k in NAME_HINT if isinstance(lv.get(k), str) and lv[k].strip()), "")
    return {"kind": kind, "section": sec, "who": who, "tan": x["tan"], "amount": round(amt, 2)}


def read_taxes(body: dict, fy: int) -> tuple[dict, list[str]]:
    """The return's taxes paid: challans (advance tax by 31 March of the year, self-assessment after), TDS and TCS
    lines, and Part B-TTI's totals."""
    notes = []
    end = f"{fy + 1}-03-31"
    pays, seen = [], set()
    for d in _dicts(body):
        lv = {_norm(k): v for k, v in d.items() if not isinstance(v, (dict, list))}
        day = _day(lv.get("datedep") or lv.get("dateofdeposit") or lv.get("depositdate"))
        amt = _num(lv.get("amt") if lv.get("amt") is not None else lv.get("amount"))
        if not day or amt is None or amt <= 0:
            continue
        bsr = re.sub(r"\D", "", str(lv.get("bsrcode") or ""))[:7]
        chl = re.sub(r"\D", "", str(lv.get("srlnoofchaln") or lv.get("challanno") or lv.get("challanserialno") or ""))[:5]
        k = (day, bsr, chl, amt)
        if k in seen:
            continue
        seen.add(k)
        pays.append({"d": day, "amount": round(amt, 2), "kind": "advance" if day <= end else "self", "bsr": bsr, "challan": chl})
    lines = []
    for x in _tds_records(body, re.compile(r"(?i)^(Schedule)?TDS1$|TDSonSalar")):
        ln = _record_line(x, "TDS", "192")
        if ln:
            lines.append(ln)
    for x in _tds_records(body, re.compile(r"(?i)^(Schedule)?TDS[23](Dtls)?$|TDSonOthThanSal|^ScheduleTDS3Dtls$|TDSOthThanSalary")):
        ln = _record_line(x, "TDS")
        if ln and not any(ln is y for y in lines):
            lines.append(ln)
    for x in _tds_records(body, re.compile(r"(?i)^(Schedule)?TCS$|^TCSDtls$")):
        ln = _record_line(x, "TCS", "206C")
        if ln:
            lines.append(ln)
    _, paid = _find_key(body, re.compile(r"(?i)^TaxesPaid$"))
    totals = {}
    if isinstance(paid, dict):
        lv = {_norm(k): _num(v) for k, v in paid.items() if not isinstance(v, (dict, list))}
        totals = {"advance": lv.get("advancetax"), "tds": lv.get("tds"), "tcs": lv.get("tcs"), "self": lv.get("selfassessmenttax"),
                  "total": lv.get("totaltaxespaid")}
    for kind, name in (("advance", "advance tax"), ("self", "self-assessment tax")):
        mine = sum(p["amount"] for p in pays if p["kind"] == kind)
        t = totals.get(kind)
        if t is not None and abs(mine - t) > 1:
            notes.append(f"Part B-TTI shows {money(t)} of {name}, but the challans read add up to {money(mine)}"
                         + ("; the challan dates aren't in the file, so enter them by hand." if mine == 0 else "; check Schedule IT."))
    for kind in ("TDS", "TCS"):
        mine = sum(ln["amount"] for ln in lines if ln["kind"] == kind)
        t = totals.get(kind.lower())
        if t is not None and abs(mine - t) > 1:
            notes.append(f"Part B-TTI shows {money(t)} of {kind}, but the {kind} lines read add up to {money(mine)}; check them against "
                         "Form 26AS.")
    return {"paid": sorted(pays, key=lambda p: p["d"]), "lines": lines, "totals": {k: v for k, v in totals.items() if v is not None}}, notes


def _filing(body: dict, fy: int, form: str) -> dict:
    """The filing date (and where it came from), the due date, the section filed under, and whether the return's own
    loss can carry forward (section 80)."""
    _, status = _find_key(body, re.compile(r"(?i)^FilingStatus$"))
    st = {_norm(k): v for k, v in status.items() if not isinstance(v, (dict, list))} if isinstance(status, dict) else {}
    sec = int(st["returnfilesec"]) if str(st.get("returnfilesec") or "").isdigit() else None
    filed, source = None, None
    _, ver = _find_key(body, re.compile(r"(?i)^Verification$"))
    if isinstance(ver, dict):
        filed = _day(_leaves(ver, 2).get("date"))
        source = "the verification date in the return" if filed else None
    if not filed:
        for d in _dicts(body):
            for k, v in d.items():
                n = _norm(k)
                if n in ("filingdate", "itrfilingdate", "dateoffilingofreturn", "efilingdate", "filedon") and _day(v):
                    filed, source = _day(v), "the filing date in the return"
                    break
            if filed:
                break
    orig = _day(st.get("origretfileddate"))
    if sec == 17 and orig:
        filed, source = orig, "the original return's filing date (this one is revised)"
    if not filed:
        _, info = _find_key(body, re.compile(r"(?i)^CreationInfo$"))
        made = _day(_leaves(info, 1).get("jsoncreationdate")) if isinstance(info, dict) else None
        if made:
            filed, source = made, "the date the file was made (the return's filing date isn't in it): change it if it differs"
    due_in = _day(st.get("itrfilingduedate"))
    business = form == "ITR-3"
    due = due_in or tax_due.return_due(fy, business=business).isoformat()
    # filed under section 139(1) (code 11), the portal took it by the due date as extended, whatever this table knows of the
    # extension; a delay condoned under section 119(2)(b) (code 20) counts as in time
    late = sec in (12, 21) or (sec not in (11, 20) and bool(filed and filed > due))
    why = None
    if sec == 12:
        why = "The return was filed late, under section 139(4)."
    elif sec == 21:
        why = "This is an updated return (section 139(8A)), which can't carry a loss forward."
    elif late and filed:
        why = f"The return was filed on {tax_due.day(date.fromisoformat(filed))}, after its due date, {tax_due.day(date.fromisoformat(due))}."
    return {"filed_on": filed, "filed_source": source, "due": due, "due_source": "the due date in the return" if due_in else
            ("the Act's date for a return with business income" if business else "the Act's date for a return without business income")
            + (", as extended by the CBDT" if tax_due.due(fy, tax_due.return_kind(business, False))["extended"] and not due_in else ""),
            "section": SECTIONS.get(sec) if sec else None, "late": late, "late_reason": why}


def read_itr(data: bytes) -> dict:
    """What a filed return's JSON says, for the user to check: the year, the form, the filing, the losses carried
    forward (Schedule CFL) and the taxes paid. Nothing is kept."""
    doc = _load(data, f"Download the return's JSON from {PORTAL_ITR}.")
    form, body = _form(doc)
    if not body:
        raise FiledError("not_itr", f"This JSON isn't an income tax return: it has no ITR form in it. Download the return's JSON from {PORTAL_ITR}.")
    ay = _ay(body)
    if ay is None or not 2015 <= ay <= 2100:
        raise FiledError("no_year", "The return's assessment year couldn't be read from this file, so its losses can't be dated. "
                                    "Enter them by hand instead.")
    fy = ay - 1
    filing = _filing(body, fy, form)
    _, cfl = _find_key(body, re.compile(r"(?i)^(Schedule)?CFL$"))
    losses, notes = read_cfl(cfl, ay, filing["late"]) if isinstance(cfl, dict) else ([], [])
    if not isinstance(cfl, dict):
        notes.append("This return has no Schedule CFL, so it carries no losses forward." if form in ("ITR-2", "ITR-3")
                     else f"An {form} has no schedule of losses carried forward; capital and business losses are carried forward in ITR-2 or ITR-3.")
    if filing["late"] and any(r["current"] and r["kind"] != "house" for r in losses):
        notes.insert(0, (filing["late_reason"] or "The return was filed after its due date.") + " So its own year's losses can't be "
                     "carried forward (section 80), except house property loss. They are shown but left out; tick them if the delay was condoned.")
    taxes, tnotes = read_taxes(body, fy)
    return {"form": form, "ay": ay, "fy": fy, "label": f"{fy_label(fy)} (AY {ay}-{str(ay + 1)[2:]})", **filing,
            "losses": losses, "taxes": taxes, "notes": notes + tnotes, "kinds": KIND_NAMES, "check": NOT_ADVICE}


# ---------- the AIS JSON ----------
INFO_KEYS = ("informationcode", "infocode", "informationdescription", "infodescription", "description", "category",
             "informationcategory", "head", "type", "section", "sectioncode", "natureofpayment", "minorhead", "minorheaddescription")
TAX_CUT = {"TDS": ("tdsdeposited", "tdsdeducted", "taxdeducted", "amountoftaxdeducted", "tdsamount"),
           "TCS": ("tcsdeposited", "tcscollected", "taxcollected", "amountoftaxcollected", "tcsamount")}
PAY_AMOUNT = ("totaltax", "totalamount", "taxamount", "amountpaid", "amount", "total")
PAY_DATE = ("dateofdeposit", "depositdate", "challandate", "dateofpayment", "paymentdate", "date")
CODE = re.compile(r"\b(TDS|TCS)\s*[-–]\s*(\d{3}[A-Z]{0,4})\b", re.I)


def _label(lv: dict) -> str:
    return " ".join(str(lv[k]) for k in INFO_KEYS if isinstance(lv.get(k), (str, int)) and not isinstance(lv.get(k), bool))


def read_ais(data: bytes) -> dict:
    """The AIS's TDS and TCS entries and its tax payments, where each entry's own fields (or the information entry it
    sits under) name it: an information code like TDS-194A or TCS-206CQ with the tax deducted or collected, or a tax
    payment named advance or self-assessment tax (or minor head 100 or 300) with its date. Others are counted, not read."""
    from .connect.docs import _filing_year, _year_in
    doc = _load(data, "Download the AIS as JSON (Services → Annual Information Statement → AIS → Download → JSON), or "
                      "enter the figures by hand.")
    nodes, parents = [], []
    stack = [(doc, -1)]
    while stack:
        n, par = stack.pop()
        if isinstance(n, dict):
            nodes.append(n)
            parents.append(par)
            par = len(nodes) - 1
            stack.extend((v, par) for v in reversed(list(n.values())) if isinstance(v, (dict, list)))
        elif isinstance(n, list):
            stack.extend((v, par) for v in reversed(n) if isinstance(v, (dict, list)))
    fy = _filing_year(nodes) or _year_in(data.decode("utf-8", "ignore")[:4000])
    labels, names, tans = [], [], []
    for n, par in zip(nodes, parents):
        lv = {_norm(k): v for k, v in n.items() if not isinstance(v, (dict, list))}
        labels.append((_label(lv) + " " + (labels[par] if par >= 0 else "")).strip())
        names.append(next((str(lv[k])[:80] for k in ("deductorname", "collectorname", "sourcename", "informationsource", "payername", "name")
                           if isinstance(lv.get(k), str) and lv[k].strip()), None) or (names[par] if par >= 0 else None))
        tans.append(next((str(v).upper() for k, v in lv.items() if "tan" in k and isinstance(v, str) and TAN.match(v.strip().upper())), None)
                    or (tans[par] if par >= 0 else None))
    found = []                 # (index, kind, section or pay kind, amount, date, bsr, challan)
    unread_at = []             # payment entries without a date or an amount
    for i, n in enumerate(nodes):
        lv = {_norm(k): v for k, v in n.items() if not isinstance(v, (dict, list))}
        lab = labels[i]
        m = CODE.search(lab)
        if m:
            kind = m.group(1).upper()
            amt = next((v for k in TAX_CUT[kind] for v in [_num(lv.get(k))] if v is not None), None)
            if amt is not None:
                if amt > 0:
                    found.append((i, kind, m.group(2).upper(), amt, None, "", ""))
                continue
        low = lab.lower()
        pay = "advance" if re.search(r"advance\s*tax|\b100\b", low) else "self" if re.search(r"self[\s-]*assessment|\b300\b", low) else None
        if pay and not CODE.search(lab):
            day = next((d for k in PAY_DATE for d in [_day(lv.get(k))] if d), None)
            amt = next((v for k in PAY_AMOUNT for v in [_num(lv.get(k))] if v is not None), None)
            if day and amt is not None and amt > 0:
                bsr = re.sub(r"\D", "", str(lv.get("bsrcode") or ""))[:7]
                chl = re.sub(r"\D", "", str(lv.get("challanno") or lv.get("challanserialnumber") or lv.get("challanserialno") or lv.get("challannumber") or ""))[:5]
                found.append((i, "PAY", pay, amt, day, bsr, chl))
            else:
                unread_at.append(i)
    # an entry whose own entries below it were read is their total: only the bottom ones count
    has_child = {parents[f[0]] for f in found}
    keep = [f for f in found if f[0] not in has_child]
    unread = sum(1 for i in unread_at if i not in has_child and not any(parents[f[0]] == i for f in found))
    lines: dict[tuple, dict] = {}
    pays, seen = [], set()
    for i, kind, what, amt, day, bsr, chl in keep:
        if kind == "PAY":
            k = (day, bsr, chl, amt)
            if k not in seen:
                seen.add(k)
                pays.append({"d": day, "amount": round(amt, 2), "kind": what, "bsr": bsr, "challan": chl})
            continue
        k = (kind, what, tans[i] or names[i] or "")
        cur = lines.setdefault(k, {"kind": kind, "section": what, "who": names[i] or "", "tan": tans[i] or "", "amount": 0.0, "entries": 0})
        cur["amount"] = round(cur["amount"] + amt, 2)
        cur["entries"] += 1
    if not lines and not pays:
        raise FiledError("nothing_read", "No TDS, TCS or tax payment entries could be read reliably from this file, so nothing is "
                                         "filled in. Enter them by hand below, or try Form 26AS as text.")
    notes = [f"{unread} payment entr{'y' if unread == 1 else 'ies'} without a date or a clear amount weren't read; enter "
             f"{'it' if unread == 1 else 'them'} by hand."] if unread else []
    if fy is None:
        notes.append("The file doesn't say which financial year it is for: pick it before you use these figures.")
    return {"source": "ais", "fy": fy, "lines": list(lines.values()), "paid": sorted(pays, key=lambda p: p["d"]), "notes": notes, "check": NOT_ADVICE}


# ---------- Form 26AS as text ----------
def _cols(cells: list[str]) -> dict[str, int]:
    """Column positions of a header row by what each says."""
    out = {}
    for i, c in enumerate(cells):
        t = c.strip().lower()
        for key, rx in (("name", r"^name of (deductor|collector)"), ("tan", r"^tan of"), ("section", r"^section"),
                        ("date", r"^transaction date|^date of deposit"), ("status", r"^status of booking"),
                        ("cut", r"^tax deducted|^tax collected"), ("deposited", r"^(tds|tcs) deposited"),
                        ("minor", r"^minor head"), ("total", r"^total tax"), ("bsr", r"^bsr code"), ("challan", r"^challan serial")):
            if re.match(rx, t) and key not in out:
                out[key] = i
    return out


def read_26as(data: bytes) -> dict:
    """Form 26AS's TDS and TCS parts (one line per deductor and section) and, in the old layout, Part C's advance and
    self-assessment tax payments, from the caret-separated text TRACES exports. Parts laid out otherwise are named."""
    if data[:4] == b"PK\x03\x04":
        raise FiledError("zip", "That's the ZIP TRACES gives. Open it (the password is your date of birth as DDMMYYYY) and upload "
                                "the .txt file inside.")
    if len(data) > MAX_FILE:
        raise FiledError("too_big", "That file is larger than 5 MB. Form 26AS as text is much smaller; check it's the right file.")
    text = data.decode("utf-8-sig", "ignore")
    rows = [ln.split("^") for ln in text.splitlines()]
    if sum(1 for r in rows if len(r) >= 5) < 3 or not re.search(r"(?i)26AS|annual tax statement|tax deducted at source", text[:20000]):
        raise FiledError("not_26as", "This isn't Form 26AS as text. On TRACES choose View As: Text, then Export as Text, and "
                                     "upload the .txt inside the ZIP; or enter the figures by hand.")
    fy = None
    for r in rows[:40]:
        for i, c in enumerate(r[:-1]):
            t = c.strip().lower()
            m = re.fullmatch(r"(20\d\d)\s*-\s*(\d\d)", r[i + 1].strip())
            if m and int(m.group(2)) == (int(m.group(1)) + 1) % 100:
                if t == "financial year":
                    fy = int(m.group(1))
                elif t == "assessment year" and fy is None:
                    fy = int(m.group(1)) - 1
    part, cols, who, tan = None, {}, "", ""
    lines: dict[tuple, dict] = {}
    pays, notes, skipped = [], [], []
    left: dict[str, float] = {}
    for r in rows:
        first = (r[0] if r else "").strip()
        m = re.match(r"(?i)^PART[\s-]*([A-Z0-9]+)\s*[-–]\s*(.*)$", first)
        if m:
            title = m.group(2).lower()
            if "collected at source" in title:
                part = "TCS"
            elif "deducted at source" in title and "15g" not in title and "buyer" not in title and "194ia" not in title:
                part = "TDS"
            elif "tax paid" in title and "other than" in title:
                part = "PAY"
            else:
                if re.search(r"deducted at source|collected at source", title) and "buyer" not in title and "15g" not in title:
                    skipped.append(f"Part {m.group(1)}")
                part = None
            cols = {}
            continue
        if part is None:
            continue
        found = _cols(r)
        if len(found) >= 2 and not any(re.fullmatch(r"\d+(\.\d+)?", c.strip()) for c in r):
            if part in ("TDS", "TCS") and "name" in found:
                cols["head"] = found
            elif part in ("TDS", "TCS") and "section" in found:
                cols["txn"] = found
            elif part == "PAY" and "minor" in found:
                cols["pay"] = found
            continue
        if part in ("TDS", "TCS"):
            h = cols.get("head")
            if h and first.isdigit():
                who = r[h["name"]].strip()[:80] if h.get("name", 99) < len(r) else ""
                tan = r[h["tan"]].strip().upper()[:10] if h.get("tan", 99) < len(r) else ""
                continue
            t = cols.get("txn")
            if t and not first and len(r) > 1 and r[1].strip().isdigit():
                get = lambda k: r[t[k]].strip() if k in t and t[k] < len(r) else ""
                amt = _num(get("deposited")) if "deposited" in t else _num(get("cut"))
                if amt is None:
                    amt = _num(get("cut"))
                if amt is None or amt <= 0:
                    continue
                status = get("status").upper()[:1]
                if status and status not in ("F", "P"):
                    left[status] = left.get(status, 0.0) + amt
                    continue
                sec = re.sub(r"[^0-9A-Z]", "", get("section").upper())[:12]
                k = (part, sec, tan or who)
                cur = lines.setdefault(k, {"kind": part, "section": sec, "who": who, "tan": tan, "amount": 0.0, "entries": 0})
                cur["amount"] = round(cur["amount"] + amt, 2)
                cur["entries"] += 1
        elif part == "PAY" and "pay" in cols and first.isdigit():
            p = cols["pay"]
            get = lambda k: r[p[k]].strip() if k in p and p[k] < len(r) else ""
            minor, amt, day = get("minor"), _num(get("total")), _day(get("date"))
            kind = "advance" if minor.lstrip("0") == "100" else "self" if minor.lstrip("0") == "300" else None
            if kind and amt and amt > 0 and day:
                pays.append({"d": day, "amount": round(amt, 2), "kind": kind, "bsr": re.sub(r"\D", "", get("bsr"))[:7],
                             "challan": re.sub(r"\D", "", get("challan"))[:5]})
            elif amt:
                notes.append(f"A Part C payment of {money(amt)} with minor head {minor or 'not shown'} isn't advance or self-assessment "
                             "tax, so it isn't read.")
    names = {"U": "unmatched", "O": "overbooked", "M": "matched with changes", "Z": "mismatched"}
    for s, a in sorted(left.items()):
        notes.append(f"{money(a)} booked with status {s} ({names.get(s, 'not final')}) isn't counted: only final (F) and provisional "
                     "(P) bookings are. Check it with the deductor.")
    if skipped:
        one = len(skipped) == 1
        notes.append(f"{', '.join(skipped)} of the statement {'is' if one else 'are'} laid out differently and "
                     f"{'was' if one else 'were'}n't read; enter any credit there by hand.")
    if not lines and not pays:
        raise FiledError("nothing_read", "No TDS, TCS or tax paid lines could be read from this Form 26AS text, so nothing is "
                                         "filled in. Enter the figures by hand.")
    if not pays and fy is not None and fy >= 2023:
        notes.append("Advance and self-assessment tax aren't in Form 26AS from FY 2023-24: the AIS's \"Payment of taxes\" has them.")
    if fy is None:
        notes.append("The file doesn't say which financial year it is for: pick it before you use these figures.")
    return {"source": "26as", "fy": fy, "lines": list(lines.values()), "paid": sorted(pays, key=lambda p: p["d"]), "notes": notes, "check": NOT_ADVICE}


def read_statement(data: bytes, filename: str = "") -> dict:
    """An AIS JSON or a Form 26AS text file, by what it is."""
    head = data.lstrip()[:1]
    if head in (b"{", b"[") or filename.lower().endswith(".json"):
        return read_ais(data)
    return read_26as(data)


# ---------- what the user confirmed ----------
def _key(uid: str) -> str:
    return f"{KEY}{uid}"


def clean_return(v) -> dict | None:
    """A confirmed return as stored: its year, form, filing and the losses left to carry into the next year."""
    if not isinstance(v, dict) or not isinstance(v.get("fy"), int) or not 2010 <= v["fy"] <= 2100:
        return None
    fy = v["fy"]
    losses = []
    for x in v.get("losses") or []:
        if not isinstance(x, dict) or x.get("kind") not in KINDS or not isinstance(x.get("fy"), int):
            continue
        a = _num(x.get("amt"))
        if a is None or a <= 0 or not fy - 20 <= x["fy"] <= fy:
            continue
        limit = CF_LIMIT[x["kind"]]
        if limit is not None and fy + 1 > x["fy"] + limit:
            continue                                   # expired after this return: nothing to carry
        losses.append({"fy": x["fy"], "kind": x["kind"], "amt": round(min(a, 1e11), 2)})
    return {"fy": fy, "form": str(v.get("form") or "")[:8], "filed_on": _day(v.get("filed_on")), "due": _day(v.get("due")),
            "late": bool(v.get("late")), "src": "itr" if v.get("src") == "itr" else "manual",
            "losses": sorted(losses, key=lambda p: (p["fy"], p["kind"]))[:MAX_LOSSES], "confirmed_at": v.get("confirmed_at")}


def load(uid: str) -> dict:
    got = db.json_value(db.get_setting(_key(uid)), {})
    got = got if isinstance(got, dict) else {}
    rets = {}
    for k, v in (got.get("returns") or {}).items() if isinstance(got.get("returns"), dict) else []:
        r = clean_return(v)
        if r and str(r["fy"]) == str(k):
            rets[r["fy"]] = r
    return {"returns": rets}


def save_return(uid: str, v: dict) -> dict:
    r = clean_return({**v, "confirmed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    if not r:
        raise FiledError("bad_return", "The return needs its financial year.")
    data = load(uid)
    data["returns"][r["fy"]] = r
    keep = dict(sorted(data["returns"].items())[-MAX_RETURNS:])
    db.set_setting(_key(uid), json.dumps({"returns": {str(k): x for k, x in keep.items()}}, separators=(",", ":")))
    return r


def delete_return(uid: str, fy: int):
    data = load(uid)
    data["returns"].pop(fy, None)
    if data["returns"]:
        db.set_setting(_key(uid), json.dumps({"returns": {str(k): x for k, x in data["returns"].items()}}, separators=(",", ":")))
    else:
        db.delete_setting(_key(uid))


def delete(uid: str):
    db.delete_setting(_key(uid))


def pools(uid: str) -> dict[int, list[dict]]:
    """The losses each confirmed return carries into the next year, by the return's year: {fy: [{fy, kind, amt}]}, of the
    kinds the tax report sets off (house property and the rest are kept, but outside the report)."""
    return {fy: [p for p in r["losses"] if p["kind"] in USED] for fy, r in load(uid)["returns"].items()}


def view(uid: str) -> dict:
    """The confirmed returns for the page, each loss with its name and the last year it can be used."""
    out = []
    for fy, r in sorted(load(uid)["returns"].items(), reverse=True):
        out.append({**r, "label": fy_label(fy), "ay_label": f"AY {fy + 1}-{str(fy + 2)[2:]}",
                    "losses": [{**p, "label": fy_label(p["fy"]), "name": KIND_NAMES[p["kind"]], "used_in_report": p["kind"] in USED,
                                "until_fy": None if CF_LIMIT[p["kind"]] is None else p["fy"] + CF_LIMIT[p["kind"]]} for p in r["losses"]]})
    return {"returns": out, "kinds": KIND_NAMES, "portal": PORTAL_ITR}


# ---------- the API ----------
router = APIRouter(tags=["tax"])


def _m():
    from . import main
    return main


class LossIn(BaseModel):
    fy: int = Field(..., ge=2000, le=2100)
    kind: str = Field(..., max_length=12)
    amt: float = Field(..., ge=0, le=1e11)


class ReturnIn(BaseModel):
    fy: int = Field(..., ge=2010, le=2100)
    form: str = Field("", max_length=8)
    filed_on: str | None = Field(None, max_length=10)
    due: str | None = Field(None, max_length=10)
    late: bool = False
    src: str = Field("manual", max_length=8)
    losses: list[LossIn] = Field(default_factory=list, max_length=MAX_LOSSES)


async def _body(request: Request) -> bytes:
    body = await request.body()
    if len(body) > MAX_FILE:
        _m().err(413, "file_too_big", "That file is larger than 5 MB. A return, AIS JSON or Form 26AS text is much smaller.")
    return body


@router.post("/tax/filed/read")
async def filed_read(request: Request, profile=Depends(person_profile)):
    """Read a filed return's JSON (the request body is the file) and say what it holds: nothing is saved until the
    user confirms (PUT /tax/filed)."""
    M = _m()
    M.throttle(profile, "tax_read", 40, 3600, "That's a lot of uploads in an hour. Try again a little later.")
    data = await _body(request)
    try:
        got = read_itr(data)
    except FiledError as e:
        M.err(400, e.code, e.message)
    except Exception as e:                       # never the file's contents in the log: the kind of error only
        print("ITR read failed:", type(e).__name__)
        M.err(400, "unreadable", f"This file couldn't be read as a return. Download the return's JSON from {PORTAL_ITR}, or enter the figures by hand.")
    return M.ok({**got, "can_save_paid": _paid_ok(profile)})


def _paid_ok(profile) -> bool:
    from .plans import allows
    return tax_pass.allows(profile, "tax_tools")


@router.get("/tax/filed")
def filed_list(profile=Depends(person_profile)):
    return _m().ok(view(profile["id"]))


@router.put("/tax/filed")
def filed_save(req: ReturnIn, profile=Depends(person_profile)):
    """Keep a return's losses carried forward, as the user confirmed or typed them: the tax report brings them into the
    years after the return's in place of what its files would carry from that year and before."""
    M = _m()
    M.throttle(profile, "tax_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    bad = [x.kind for x in req.losses if x.kind not in KINDS]
    if bad:
        M.err(400, "bad_kind", "A loss's kind isn't one the return has.")
    if any(x.fy > req.fy for x in req.losses):
        M.err(400, "bad_year", "A loss can't arise after the return's own year.")
    try:
        save_return(profile["id"], req.model_dump())
    except FiledError as e:
        M.err(400, e.code, e.message)
    return M.ok(view(profile["id"]))


@router.delete("/tax/filed")
def filed_delete(fy: int = Query(..., ge=2010, le=2100), profile=Depends(person_profile)):
    _m().throttle(profile, "tax_edit", 120, 3600, "That's a lot of changes in an hour. Try again a little later.")
    delete_return(profile["id"], fy)
    return _m().ok(view(profile["id"]))


@router.post("/money/tax-paid/read")
async def paid_read(request: Request, filename: str = Query("", max_length=200), profile=Depends(person_profile)):
    """Read an AIS JSON or Form 26AS text (the request body is the file) for its TDS, TCS and tax payments: nothing is
    saved; the page shows what was read and saves what the user keeps (PUT /money/advance-tax)."""
    M = _m()
    M.need(profile, "tax_tools", "Taxes paid")
    M.throttle(profile, "tax_read", 40, 3600, "That's a lot of uploads in an hour. Try again a little later.")
    data = await _body(request)
    try:
        got = read_statement(data, filename)
    except FiledError as e:
        M.err(400, e.code, e.message)
    except Exception as e:
        print("tax statement read failed:", type(e).__name__)
        M.err(400, "unreadable", "This file couldn't be read reliably, so nothing is filled in. Enter the figures by hand.")
    return M.ok(got)
