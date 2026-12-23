"""B: the company's results as it files them with the exchange in XBRL (company plan 3.7, 9.3, phase 3): a second source beside the stored
page for the latest 8 quarters and 2 years, and the parts no page states: exceptional items, other income, segments by quarter, the
auditor's opinion, and (figures/rpt.py) the half-yearly related-party transactions.

The filing: since the quarter to Dec 2024 every listed company files its results, its related-party transactions (with the half-year's
results) and its statement on audit qualifications (with the year's audited results) as one "Integrated Filing - Financials" XBRL
document, standalone and consolidated, listed by the exchange per company (the list the sector figures already read:
intel/sector_metrics.LIST_PATH) and fetched from its archive (shareholders.fetch_xbrl: the archive's hosts, the size cap). No new
source, no new client.

Reading (`parse`, READER the version): one pass over the document; the contexts without a dimension give the quarter (a duration of
80-100 days ending at the latest end), the year to date (the longest ending there) and the instant; the lines (LINES: the element names
of the taxonomy's general format, matched exactly and then by their words) are kept in ₹ crore (EPS in ₹). Contexts on a segment axis give
the segments (name, revenue, result) of the quarter; contexts on a related-party axis give the RPT lines (figures/rpt.py); a text element
on the audit opinion or qualification gives the opinion. A document none of whose elements is a known line is "not read" (`bad`), never
guessed. The element names are the taxonomy's as published; a version that renames them is read as "not read" until READER is raised.

Fetching (`refresh`, for one company, never always-on): called in the company decks' idle turn (figures/upkeep.py) for companies whose
deck can be built (a kept long piece), at most DOCS_PER_TURN documents a call, PAUSE apart, each inside the memory guard's turn; the
exchange's own rate limit and circuit ("metrics") apply. What is read is kept compactly in the shared store (KIND, [region, symbol]):
the list's rows wanted (the latest WANT_QUARTERS quarter ends on each basis) and each document's parsed figures by its link, bounded
(MAX_BYTES), written only when changed.

The model's part (`results`, pure): ResultsFiled (quarters and years to date on both bases, segments by quarter, audit opinions, the count
of quarters with an exceptional item) and, through figures/rpt.py, RelatedParty."""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timezone
from xml.etree import ElementTree

from ...theme_engine import hashing
from ...theme_engine.contracts import FigureValue, Period, SourceRef
from ..contracts import FILED_LINES, AuditOpinion, DataGap, FiledPeriod, ResultsFiled, SegmentPeriod, SegmentRow

KIND = "company:filed"
SCHEMA = "company-filed/1"
READER = 2                       # depth210: 2 also keeps the cost lines, the balances and the named expenses (EXTRA, BALANCES, `named`)
WANT_QUARTERS = 8
DOCS_PER_TURN = 4
PAUSE = 1.0
MAX_BYTES = 360 * 1024
SEGMENTS_MAX = 16
CRORE = 1e7
LIST_TYPE = "Integrated Filing- Financials"

# line -> the taxonomy's element names, in order (exact), then a pattern over the names (the first match)
LINES = {
    "revenue": (("RevenueFromOperations",), r"^RevenueFromOperations"),
    "other_income": (("OtherIncome",), r"^OtherIncome$"),
    "total_income": (("Income", "TotalIncome"), r"^TotalIncome$"),
    "expenses": (("Expenses", "TotalExpenses"), r"^TotalExpenses$"),
    "finance_costs": (("FinanceCosts",), r"^FinanceCost"),
    "dep": (("DepreciationDepletionAndAmortisationExpense", "DepreciationAndAmortisationExpense"), r"^Depreciation\w*Expense$"),
    "pbt_before_exceptional": (("ProfitBeforeExceptionalItemsAndTax",), r"^ProfitLossBeforeExceptionalItemsAndTax$"),
    "exceptional": (("ExceptionalItemsBeforeTax", "ExceptionalItems"), r"^ExceptionalItems"),
    "pbt": (("ProfitBeforeTax", "ProfitLossBeforeTax"), r"^ProfitLossBeforeTax$"),
    "tax": (("TaxExpense", "TotalTaxExpenses", "TaxExpenses"), r"^(?:Total)?TaxExpenses?$"),
    "profit": (("ProfitLossForPeriod", "ProfitLossForThePeriod", "ProfitLossForPeriodFromContinuingOperations"), r"^ProfitLossForThe?Period$"),
    "profit_owners": (("ProfitOrLossAttributableToOwnersOfParent", "ProfitLossAttributableToOwnersOfParent"),
                      r"^Profit\w*AttributableToOwnersOfParent$"),
    "eps": (("BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations", "BasicEarningsLossPerShareFromContinuingOperations",
             "BasicEarningsPerShare"), r"^BasicEarnings\w*PerShare"),
}
# depth210: what the industry's own measures are worked out from (figures/worked.py): the cost lines the results format itself holds (never a
# FILED_LINES line: no page prints them on their own), exact element names, ₹ crore
EXTRA = {"materials": ("CostOfMaterialsConsumed",), "purchases": ("PurchasesOfStockInTrade",),
         "stock_change": ("ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade",),
         "interest_earned": ("InterestEarned",), "interest_expended": ("InterestExpended",),
         "interest_on_loans": ("InterestOrDiscountOnAdvancesOrBills",), "operating_expenses": ("OperatingExpenses",),
         "impairment": ("ImpairmentOnFinancialInstruments",)}
# ... and the balances at the filing's period end (the half-year's and the year's results hold them)
BALANCES = {"borrowings_long": ("BorrowingsNoncurrent",), "borrowings_short": ("BorrowingsCurrent",), "borrowings": ("Borrowings",),
            "debt_securities": ("DebtSecurities",), "subordinated": ("SubordinatedLiabilities",), "deposits": ("Deposits",),
            "cash": ("CashAndCashEquivalents",), "bank_balances": ("BankBalanceOtherThanCashAndCashEquivalents",),
            "current_investments": ("CurrentInvestments",), "receivables": ("TradeReceivablesCurrent", "TradeReceivables"),
            "loans": ("Loans",), "advances": ("Advances",)}
NAMED_MAX = 12                   # expenses the company itemises by name ("Power and Fuel Expense", "Advertising and promotion") kept a filing
SEGMENT_AXIS = re.compile(r"segment", re.I)
SEGMENT_NAME = re.compile(r"^(?:DescriptionOf(?:Reportable)?Segment|NameOf(?:The)?(?:Reportable)?Segment|SegmentName|DescriptionOfSegments?)$", re.I)
SEGMENT_REVENUE = re.compile(r"^(?:SegmentRevenue|SegmentRevenueFromOperations|RevenueFromOperations|Revenue|RevenueFromSegment\w*)$", re.I)
SEGMENT_RESULT = re.compile(r"^(?:SegmentResult|SegmentResults|SegmentProfitLoss\w*|ProfitLossBeforeTaxAndFinanceCosts\w*|SegmentProfit\w*)$", re.I)
NOT_A_SEGMENT = re.compile(r"unallocable|unallocated|eliminat|inter[- ]?segment|^\s*total|^\s*less\b|^\s*add\b|^\s*net\b|reconcil", re.I)
GENERIC_MEMBER = re.compile(r"(?:context|member|domain)\s*_?\d*$|^\w*?\d+$|^[A-Za-z]+_[A-Za-z0-9_]+$", re.I)
AUDIT_NAME = re.compile(r"(?:Audit|Auditor)\w*(?:Opinion|Qualification|Report)|ModifiedOpinion|TypeOfAuditQualification", re.I)


class BadFiling(ValueError):
    """The document isn't a results filing this reads."""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) < 1e18 else None


def _iso(s) -> str | None:
    try:
        return date.fromisoformat(str(s).strip()[:10]).isoformat()
    except ValueError:
        return None


def read_xbrl(data: bytes | str) -> tuple[dict, list[tuple[str, str, str]]]:
    """(contexts, facts) of an XBRL instance: {id: {"start", "end", "instant", "dims": [(axis, member)]}} and [(context id, element's
    local name, text)]. A document with a DTD is refused (entity tricks)."""
    raw = data.encode() if isinstance(data, str) else bytes(data)
    if b"<!DOCTYPE" in raw[:4000].upper() or b"<!ENTITY" in raw.upper():
        raise BadFiling("an XBRL document never needs a DTD")
    try:
        root = ElementTree.fromstring(raw)   # nosec B314: a document with a DTD is refused above
    except ElementTree.ParseError:
        raise BadFiling("not XML") from None
    ctx: dict[str, dict] = {}
    facts: list[tuple[str, str, str]] = []
    for el in root:
        tag = _local(el.tag)
        if tag == "context":
            c = {"start": None, "end": None, "instant": None, "dims": []}
            for x in el.iter():
                t = _local(x.tag)
                if t in ("startDate", "endDate", "instant"):
                    c[{"startDate": "start", "endDate": "end", "instant": "instant"}[t]] = _iso(x.text)
                elif x.get("dimension"):
                    axis = _local(x.get("dimension").split(":")[-1])
                    member = " ".join((x.text or "").split()) or " ".join(" ".join(y.text or "" for y in x).split())
                    c["dims"].append((axis, member.split(":")[-1] if t == "explicitMember" else member))
            ctx[el.get("id") or ""] = c
        elif el.get("contextRef"):
            facts.append((el.get("contextRef"), tag, " ".join((el.text or "").split())))
    return ctx, facts


def _months(start: str | None, end: str | None) -> int | None:
    if not start or not end:
        return None
    return max(1, round(((date.fromisoformat(end) - date.fromisoformat(start)).days + 1) / 30.44))


def _line(values: dict[str, float], line: str) -> float | None:
    exact, pat = LINES[line]
    for n in exact:
        if n in values:
            return values[n]
    rx = re.compile(pat)
    return next((v for k, v in sorted(values.items()) if rx.search(k)), None)


def _lines(values: dict[str, float]) -> dict[str, float]:
    out = {}
    for line in FILED_LINES:
        v = _line(values, line)
        if v is not None:
            out[line] = (round(v, 2) if line == "eps" else round(v / CRORE, 2)) + 0.0          # never a "-0.0"
    return out


def _named(ctx: dict, facts: list, qk: str | None) -> list[dict]:
    """depth210: the expenses the filing itemises by name for the quarter, [{"name", "v"}] in ₹ crore, as filed ("Power and Fuel Expense",
    "Advertising and promotion"); a line only called other expenses is left out."""
    if qk is None:
        return []
    want = (ctx[qk]["start"], ctx[qk]["end"])
    rows: dict[str, dict] = {}
    for cid, name, text in facts:
        c = ctx.get(cid) or {}
        if (c.get("start"), c.get("end")) != want or len(c.get("dims") or []) != 1:
            continue
        if name in ("DescriptionOfOtherExpenses", "DescriptionOfOperatingExpenses") and text:
            rows.setdefault(cid, {})["name"] = text[:80]
        elif name in ("OtherExpenses", "OtherOperatingExpenses") and _num(text) is not None:
            rows.setdefault(cid, {})["v"] = round(_num(text) / CRORE, 2)
    return [r for r in rows.values() if r.get("name") and r.get("v") is not None
            and not re.fullmatch(r"\W*(?:any )?others?(?: operating)?(?: expen[sc]es?| expenditures?)?\W*", r["name"], re.I)][:NAMED_MAX]


def _exact(values: dict[str, float], table: dict) -> dict[str, float]:
    """The table's lines by their exact element names (the first of each a filing holds), in ₹ crore."""
    got = {k: next((values[n] for n in names if n in values), None) for k, names in table.items()}
    return {k: round(v / CRORE, 2) + 0.0 for k, v in got.items() if v is not None}


def _segments(ctx: dict, facts: list, start: str | None, end: str) -> list[dict]:
    """The quarter's segments: contexts on a segment axis over the quarter (or ending at `end` when no quarter span is known)."""
    rows: dict[str, dict] = {}
    for cid, name, text in facts:
        c = ctx.get(cid) or {}
        dims = [d for d in c.get("dims") or [] if SEGMENT_AXIS.search(d[0])]
        if not dims or (c.get("end") or c.get("instant")) != end or (start and c.get("start") and c["start"] != start):
            continue
        key = f"{dims[0][0]}|{dims[0][1]}"
        r = rows.setdefault(key, {"member": dims[0][1], "name": "", "revenue": None, "result": None})
        if SEGMENT_NAME.match(name) and text:
            r["name"] = text[:80]
        elif SEGMENT_REVENUE.match(name) and r["revenue"] is None and _num(text) is not None:
            r["revenue"] = round(_num(text) / CRORE, 2)
        elif SEGMENT_RESULT.match(name) and r["result"] is None and _num(text) is not None:
            r["result"] = round(_num(text) / CRORE, 2)
    out = []
    for r in rows.values():
        name = r["name"] or ("" if GENERIC_MEMBER.search(r["member"] or "") else re.sub(r"(?<=[a-z])(?=[A-Z])", " ", r["member"] or "").strip())
        if not name or NOT_A_SEGMENT.search(name) or (r["revenue"] is None and r["result"] is None):
            continue
        out.append({"name": name, "revenue": r["revenue"], "result": r["result"]})
    out.sort(key=lambda r: -(r["revenue"] or 0.0))
    return out[:SEGMENTS_MAX]


def _audit(facts: list) -> dict | None:
    """The auditor's opinion as a text element of the filing states it, or None."""
    for _cid, name, text in facts:
        if not AUDIT_NAME.search(name) or not text or len(text) < 4 or re.fullmatch(r"(?i)n\.?a\.?|not applicable|nil|-", text):
            continue
        t = text.lower()
        if re.search(r"\bun-?modified\b|\bunqualified\b", t):
            return {"opinion": "unmodified", "kind": "", "quote": text[:240]}
        kind = next((k for k in ("qualified", "adverse", "disclaimer") if re.search(rf"\b{k}", t)), "")
        if kind or re.search(r"\bmodified\b", t):
            return {"opinion": "modified", "kind": kind, "quote": text[:240]}
    return None


def parse(data: bytes | str) -> dict:
    """One results filing as {"symbol", "end", "start", "ytd_start", "basis", "q": {line: value}, "ytd": {...}, "segments", "audit",
    "rpt"} (see the module's note); raises BadFiling when it is not one this reads."""
    from . import rpt
    ctx, facts = read_xbrl(data)
    plain = {cid: c for cid, c in ctx.items() if not c["dims"] and (c["end"] or c["instant"])}
    used = {cid for cid, _n, _t in facts}
    spans = {cid: c for cid, c in plain.items() if c["start"] and c["end"] and cid in used}
    if not spans:
        raise BadFiling("no period")
    end = max(c["end"] for c in spans.values())
    at_end = {cid: c for cid, c in spans.items() if c["end"] == end}
    qk = next((cid for cid, c in sorted(at_end.items(), key=lambda t: t[1]["start"], reverse=True)
               if 80 <= (date.fromisoformat(c["end"]) - date.fromisoformat(c["start"])).days <= 100), None)
    yk = min(at_end, key=lambda cid: at_end[cid]["start"]) if at_end else None
    at_day = {cid for cid, c in plain.items() if c["instant"] == end}
    vals: dict[str, dict[str, float]] = {}
    held: dict[str, float] = {}
    meta: dict[str, str] = {}
    for cid, name, text in facts:
        if name in ("Symbol", "NatureOfReportStandaloneConsolidated", "ScripCode") and text and name not in meta:
            meta[name] = text
        if cid in (qk, yk):
            x = _num(text)
            if x is not None:
                vals.setdefault(cid, {}).setdefault(name, x)
        elif cid in at_day:
            x = _num(text)
            if x is not None:
                held.setdefault(name, x)
    q, ytd = _lines(vals.get(qk) or {}), _lines(vals.get(yk) or {})
    if not q and not ytd:
        raise BadFiling("no results line the reader knows")
    nature = str(meta.get("NatureOfReportStandaloneConsolidated") or "").lower()
    start = at_end[qk]["start"] if qk else None
    return {"symbol": str(meta.get("Symbol") or "").upper(), "end": end, "start": start,
            "ytd_start": at_end[yk]["start"] if yk else None, "basis": "standalone" if "standalone" in nature else "consolidated",
            "q": q, "ytd": ytd if yk != qk else {}, "segments": _segments(ctx, facts, start, end), "audit": _audit(facts),
            "rpt": rpt.rows_of(ctx, facts), "cost": _exact(vals.get(qk) or {}, EXTRA),
            "cost_ytd": _exact(vals.get(yk) or {}, EXTRA) if yk != qk else {}, "balance": _exact(held, BALANCES), "named": _named(ctx, facts, qk)}


# ---------- the exchange's list, and one company's refresh ----------
_KIND = re.compile(r"INTEGRATED_FILING_([A-Z]+)_", re.I)


def _quarter_end(v) -> str | None:
    """"31-Mar-2026" as 2026-03-31."""
    try:
        return datetime.strptime(str(v or "").strip()[:11].title(), "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def list_rows(data) -> list[dict]:
    """The exchange's integrated-filing list as [{"end", "basis", "kind", "url", "filed"}]: the newest filing of each (quarter end,
    basis) with an XBRL document on the archive, newest quarter first."""
    from ... import shareholders
    rows = data.get("data") if isinstance(data, dict) else data
    best: dict[tuple, dict] = {}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or "financial" not in str(r.get("type") or "Financials").lower():
            continue
        url = str(r.get("xbrl") or "").strip()
        end = _quarter_end(r.get("qe_Date"))
        if not end or not shareholders._xbrl_ok(url):
            continue
        cons = str(r.get("consolidated") or "").lower()
        basis = "standalone" if ("standalone" in cons or "non-consolidated" in cons) else "consolidated"
        try:
            filed = datetime.strptime(str(r.get("broadcast_Date") or "").strip().title(), "%d-%b-%Y %H:%M:%S").isoformat(timespec="minutes")
        except ValueError:
            filed = ""
        m = _KIND.search(url)
        k = (end, basis)
        if k not in best or filed > best[k]["filed"]:
            best[k] = {"end": end, "basis": basis, "kind": m.group(1).upper() if m else "", "url": url, "filed": filed}
    return sorted(best.values(), key=lambda x: (x["end"], x["basis"] == "consolidated"), reverse=True)


def wanted(rows: list[dict]) -> list[dict]:
    """The latest WANT_QUARTERS quarter ends on each basis, newest first, consolidated before standalone in a quarter (pure)."""
    out = []
    for basis in ("consolidated", "standalone"):
        out += [r for r in rows if r["basis"] == basis][:WANT_QUARTERS]
    return sorted(out, key=lambda x: (x["end"], x["basis"] == "consolidated"), reverse=True)


def _store_get(region: str, symbol: str) -> dict | None:
    from ... import computed
    hit = computed.get(KIND, [region, symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def _store_put(region: str, symbol: str, value: dict) -> bool:
    from ... import computed
    return computed.put(KIND, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


def stored(region: str, symbol: str) -> dict | None:
    """The kept piece (the capture route's reader, company_engine/inputs)."""
    return _store_get(region, symbol)


def compact(parsed: dict, row: dict) -> dict:
    """What is kept of one parsed document (pure)."""
    from . import rpt
    return {"end": parsed.get("end") or row["end"], "start": parsed.get("start"), "ytd_start": parsed.get("ytd_start"),
            "basis": row["basis"], "kind": row.get("kind") or "", "filed": row.get("filed") or "", "url": row["url"], "reader": READER,
            "q": parsed.get("q") or {}, "ytd": parsed.get("ytd") or {}, "segments": parsed.get("segments") or [],
            "audit": parsed.get("audit"), "rpt": rpt.kept(parsed.get("rpt")),
            **{k: parsed[k] for k in ("cost", "cost_ytd", "balance", "named") if parsed.get(k)}}


def piece_of(old: dict | None, rows: list[dict], docs: dict[str, dict], now: str) -> dict:
    """The kept piece after one refresh: the wanted rows and their documents only, cut to MAX_BYTES by dropping the oldest documents'
    RPT lines, then the oldest documents (pure)."""
    want = wanted(rows)
    urls = {r["url"] for r in want}
    docs = {u: d for u, d in docs.items() if u in urls}
    out = {"schema": SCHEMA, "reader": READER, "listed_at": now, "rows": want, "docs": docs,
           "none": "" if rows else "the exchange lists no results filing in XBRL for the company"}

    def size():
        return len(json.dumps(out, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8"))
    for u in sorted(docs, key=lambda u: docs[u].get("end") or ""):
        if size() <= MAX_BYTES:
            break
        if (docs[u].get("rpt") or {}).get("rows"):
            docs[u]["rpt"] = {**docs[u]["rpt"], "rows": [], "cut": True}
    while size() > MAX_BYTES and docs:
        docs.pop(min(docs, key=lambda u: docs[u].get("end") or ""))
    out["hash"] = hashing.content_hash({k: out[k] for k in ("rows", "docs", "none")})
    return out


def refresh(region: str, symbol: str, nse=None, fetch=None, limit: int = DOCS_PER_TURN, now: datetime | None = None, get=None, put=None,
            sleep=time.sleep) -> dict:
    """One company's results filings brought up to date (see the module's note): {"listed", "read", "left", "kept"}. Raises the
    exchange's SourceError when the list is turned away (the idle turn tries again later); a document turned away stops the turn."""
    from ... import memguard, shareholders
    from ...intel import sector_metrics
    from ...intel.net import SourceError
    if region != "IN":
        return {"listed": 0, "read": 0, "left": 0, "kept": False}
    now_s = (now or datetime.now(timezone.utc)).isoformat(timespec="minutes")
    nse = shareholders._nse(nse)
    fetch = fetch or (lambda url: shareholders.fetch_xbrl(nse, url))
    data = nse._get(sector_metrics.LIST_PATH, {"index": "equities", "symbol": symbol, "type": LIST_TYPE}, referer=sector_metrics.REFERER,
                    circuit="metrics")
    rows = list_rows(data)
    old = (get or _store_get)(region, symbol)
    docs = {u: d for u, d in ((old or {}).get("docs") or {}).items() if isinstance(d, dict)}
    # depth210: a document an earlier reader read is read again, newest first, and kept as it was read until then (a raised READER never
    # empties the piece: only DOCS_PER_TURN documents are read a turn)
    todo = [r for r in wanted(rows) if int((docs.get(r["url"]) or {}).get("reader") or 0) < READER]
    read = 0
    for r in todo[:max(0, limit)]:
        try:
            with memguard.heavy("company filings"):
                docs[r["url"]] = compact(parse(fetch(r["url"])), r)
        except SourceError as e:
            if getattr(e, "busy", False):
                break
            docs[r["url"]] = {"end": r["end"], "basis": r["basis"], "url": r["url"], "filed": r["filed"], "reader": READER, "bad": str(e)[:120]}
        except BadFiling as e:
            docs[r["url"]] = {"end": r["end"], "basis": r["basis"], "url": r["url"], "filed": r["filed"], "reader": READER, "bad": str(e)[:120]}
        read += 1
        if read < min(limit, len(todo)):
            sleep(PAUSE)
    new = piece_of(old, rows, docs, now_s)
    kept = False
    if not isinstance(old, dict) or old.get("hash") != new["hash"]:
        kept = bool((put or _store_put)(region, symbol, new))
    return {"listed": len(rows), "read": read, "left": max(0, len(todo) - read), "kept": kept}


# ---------- the model's part ----------
def _label(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%b %Y")


def _fv(line: str, v: float, end: str, months: int, basis: str, src: SourceRef) -> FigureValue:
    unit = "₹" if line == "eps" else "₹ crore"
    return FigureValue(key=f"filed:{line}", value=float(v), unit=unit, currency="INR", period=Period(label=_label(end), end=end, months=months),
                       basis=basis, source=src, flags=["as filed with the exchange (results XBRL)"])


def _period(d: dict, part: str, months: int) -> FiledPeriod | None:
    vals = d.get(part) or {}
    if not vals or not d.get("end"):
        return None
    src = SourceRef(kind="results_xbrl", ref=str(d.get("url") or ""), as_of=str(d.get("filed") or "")[:10] or None)
    return FiledPeriod(period_end=d["end"], label=_label(d["end"]), months=months, basis=d.get("basis") or "consolidated",
                       lines={k: _fv(k, v, d["end"], months, d.get("basis") or "consolidated", src) for k, v in vals.items()
                              if k in FILED_LINES and isinstance(v, (int, float))},
                       filed=str(d.get("filed") or "")[:10] or None, source_ref=src)


def docs_of(piece: dict | None) -> list[dict]:
    """The kept documents that were read, oldest first (pure)."""
    return sorted((d for d in ((piece or {}).get("docs") or {}).values() if isinstance(d, dict) and not d.get("bad") and d.get("end")),
                  key=lambda d: (d["end"], d.get("basis") != "consolidated"))


def results(inputs: dict) -> tuple[ResultsFiled, list[DataGap]]:
    """The model's ResultsFiled from the kept piece (inputs' "filed" part; see the module's note)."""
    region = str(inputs.get("region") or "")
    if region != "IN":
        return ResultsFiled(state="not_filed", source="results are filed with the SEC in this market (read as the company facts)",
                            reader=READER), []
    piece = inputs.get("filed") if isinstance(inputs.get("filed"), dict) else None
    if piece is None:
        # nothing stored: said by the state (the deck names it from there), not as a gap
        return ResultsFiled(state="not_read", reader=READER,
                            note="the company's results filings are read in the idle turn once its deck can be built"), []
    if piece.get("none"):
        return ResultsFiled(state="not_filed", source=str(piece["none"]), reader=READER), []
    docs = docs_of(piece)
    quarters = [p for d in docs if (p := _period(d, "q", 3))]
    ytd = [p for d in docs if (m := _months(d.get("ytd_start"), d.get("end"))) and m > 3 and (p := _period(d, "ytd", m))]
    main = "consolidated" if any(d.get("basis") == "consolidated" for d in docs) else "standalone"
    segs = []
    for d in docs:
        if d.get("basis") != main or not d.get("segments"):
            continue
        tot = sum(s["revenue"] for s in d["segments"] if isinstance(s.get("revenue"), (int, float)) and s["revenue"] > 0)
        rows = [SegmentRow(name=s["name"], revenue=s.get("revenue"), ebit=s.get("result"),
                           share_pct=round(s["revenue"] / tot * 100, 1) if tot and isinstance(s.get("revenue"), (int, float)) else None,
                           ebit_margin=round(s["result"] / s["revenue"] * 100, 1) if s.get("revenue") and s.get("result") is not None else None)
                for s in d["segments"]]
        segs.append(SegmentPeriod(period_end=d["end"], label=_label(d["end"]), unit="₹ crore", basis="revenue", segments=rows,
                                  source_ref=SourceRef(kind="results_xbrl", ref=str(d.get("url") or ""), as_of=str(d.get("filed") or "")[:10] or None)))
    said: dict[str, dict] = {}              # one opinion a year end: the main basis' filing, else the other's
    for d in docs:
        if isinstance(d.get("audit"), dict) and d["audit"].get("opinion") in ("unmodified", "modified"):
            if d["end"] not in said or d.get("basis") == main:
                said[d["end"]] = d
    audit = [AuditOpinion(period_end=d["end"], label=_label(d["end"]), opinion=d["audit"]["opinion"], kind=d["audit"].get("kind") or "",
                          quote=d["audit"].get("quote") or "", filed=str(d.get("filed") or "")[:10] or None,
                          source_ref=SourceRef(kind="results_xbrl", ref=str(d.get("url") or ""), as_of=str(d.get("filed") or "")[:10] or None))
             for _e, d in sorted(said.items())]
    mq = [q for q in quarters if q.basis == main][-WANT_QUARTERS:]
    exc = sum(1 for q in mq if (fv := q.lines.get("exceptional")) is not None and abs(fv.value or 0.0) >= 0.005)
    bad = [d for d in ((piece.get("docs") or {}).values()) if isinstance(d, dict) and d.get("bad")]
    left = [r for r in piece.get("rows") or [] if r.get("url") not in (piece.get("docs") or {})]
    gaps = []
    if left or bad:
        gaps.append(DataGap(section="results", what=f"{len(left) + len(bad)} of the company's results filings in XBRL "
                            + ("not read yet" if left and not bad else "not in a shape the reader knows" if bad and not left
                               else "not read yet or not in a shape the reader knows"), why="not_read_yet"))
    state = "ok" if quarters or ytd else "not_read"
    return ResultsFiled(state=state, quarters=quarters, ytd=ytd, segments=segs, audit=audit, exceptional_quarters=exc, exceptional_of=len(mq),
                        since=docs[0]["end"] if docs else None, until=docs[-1]["end"] if docs else None,
                        source="the company's results filed with the exchange (integrated filing, XBRL)",
                        note=f"{len(docs)} filings read" + (f", {len(left)} listed and not read yet" if left else ""), reader=READER), gaps
