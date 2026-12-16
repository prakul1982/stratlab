"""B: related-party transactions (company plan 3.7 "Related-party transactions", 5.1 `rpt_growth` and `rpt_loans`, phase 3): SEBI LODR
Reg 23(9)'s half-yearly disclosure, on a consolidated basis, in the format SEBI prescribes: for each line the counterparty, its relation
to the listed entity, the type of transaction, its value in the half-year, the balances due at the start and end, and, for loans,
inter-corporate deposits, advances and investments given, their nature.

Where it comes from: since the half-year to Mar 2025 it is part of the company's "Integrated Filing - Financials" XBRL with the half-year's
results (the second and fourth quarters), so figures/results_xbrl.py reads it from the same documents (no read of its own): `rows_of`
takes the document's contexts on a related-party axis and returns the lines; `kept` is what the store keeps of them.

How a line is read (READER the version; the element names are matched by their words, so the taxonomy's versions all read):
- `group` (our fixed rule over the filed relation, GROUPS, first match): "subsidiary" (not a fellow subsidiary), "associate_jv",
  "promoter_group" (the promoter, a holding or fellow-group company, an entity the promoters, directors or key managerial people control or
  significantly influence), "kmp" (a director, key managerial person or relative), else "other";
- `kind` from the filed type (and the nature of a loan, deposit, advance or investment where filed), KINDS, first match;
- `given`: a loan, inter-corporate deposit, advance or investment the filing states it gave (its nature column), or a guarantee given.
Values in ₹ crore (the XBRL states rupees). A document with related-party contexts but none of the lines' elements is "not read".

The model's part (`related_party`, pure): RelatedParty by half-year, oldest first, with the total, the promoter group's part, what was
given (closing balance where filed, else the half-year's value), the half-year's revenue from the same filings (the second quarter's
6-month year to date; for the fourth, the year's less the first half's) and the total's share of it."""
from __future__ import annotations

import re
from datetime import date

from ...theme_engine.contracts import FigureValue, Period, SourceRef
from ..contracts import DataGap, RelatedParty, RptPeriod, RptRow

READER = 1
CRORE = 1e7
RPT_ROWS = 20                           # the largest lines kept in the model a half-year
KEEP_ROWS = 60                          # the largest lines kept in the store a document
KEEP_PERIODS = 8
RPT_AXIS = re.compile(r"relatedparty|related_party|\brpt|counterparty", re.I)
FIELDS = {
    "party": re.compile(r"^NameOf(?:The)?(?:ListedEntity|Party|Entity)\w*EnteringIntoTheTransaction|^NameOfTheListedEntity", re.I),
    "counterparty": re.compile(r"^NameOf(?:The)?(?:Counter ?party|RelatedParty)|^CounterpartyName$|^NameOfCounterParty", re.I),
    "relation": re.compile(r"^Relationship\w*", re.I),
    "type": re.compile(r"^(?:TypeOf(?:The)?RelatedPartyTransaction|TypeOfTransaction|NatureOfTransaction|DescriptionOfTypeOfRelatedPartyTransaction)\w*$", re.I),
    "value": re.compile(r"^ValueOf(?:The)?(?:Related ?Party)?Transactions?DuringThe(?:Reporting)?Period|^ValueOfTransactionDuringReportingPeriod|"
                        r"^TransactionValueDuringThePeriod", re.I),
    "approved": re.compile(r"ApprovedByTheAuditCommittee|AsApprovedByAuditCommittee", re.I),
    "opening": re.compile(r"^OpeningBalance", re.I),
    "closing": re.compile(r"^ClosingBalance", re.I),
    "nature": re.compile(r"^NatureOf(?:The)?(?:Loans?|LoanOrAdvance|LoansOrIntercorporateDepositsOrAdvancesOrInvestments|Investment)\w*$", re.I),
}
GROUPS = (
    ("subsidiary", re.compile(r"^(?!.*\bfellow\b).*\bsubsidiar(?:y|ies)\b", re.I)),
    ("associate_jv", re.compile(r"\bassociate\b|\bjoint venture\b|\bjv\b|\bjoint operation\b", re.I)),
    ("promoter_group", re.compile(r"\bpromoter|\bholding compan|\bultimate (?:holding|parent)|\bparent compan|\bfellow subsidiar|\bgroup compan|"
                                  r"\benterprises?\b|\bentit(?:y|ies)\b|\bcontrolled by\b|\bsignificant(?:ly)? influence|\bcommon control|"
                                  r"\bcompan(?:y|ies) in which\b|\bfirms?\b|\btrusts?\b|\bllp\b", re.I)),
    ("kmp", re.compile(r"key managerial|\bkmp\b|\bdirectors?\b|\brelatives?\b|\bmanaging director\b|\bchief\b|\bwhole[- ]time\b", re.I)),
)
KINDS = (
    ("guarantee_given", re.compile(r"guarantee|security (?:given|provided)|collateral|comfort letter", re.I)),
    ("loan_given", re.compile(r"loans?\b.{0,25}\b(?:given|granted|advanced|extended|provided|to\b)|inter[- ]?corporate deposits? (?:given|placed)|"
                              r"\badvances? (?:given|paid)|\bloan (?:to|given)", re.I)),
    ("loan_taken", re.compile(r"loans?\b.{0,25}\b(?:taken|received|availed|from\b)|borrowing|inter[- ]?corporate deposits? (?:taken|received|accepted)", re.I)),
    ("investment", re.compile(r"\binvestment|subscription (?:to|of)|purchase of (?:shares|securities|equity|debentures)", re.I)),
    ("deposit", re.compile(r"\bdeposits?\b|\bicds?\b", re.I)),
    ("remuneration", re.compile(r"remuneration|salary|salaries|sitting fees?|commission to directors|managerial", re.I)),
    ("dividend", re.compile(r"dividend", re.I)),
    ("interest", re.compile(r"\binterest\b", re.I)),
    ("rent", re.compile(r"\brent\b|lease", re.I)),
    ("sale", re.compile(r"\bsales?\b|\bsold\b|supply of|rendering of services|services rendered|income from|revenue", re.I)),
    ("purchase", re.compile(r"purchases?|services (?:received|availed)|availing|procurement|expenses? (?:paid|reimbursed)|reimbursement", re.I)),
)
GIVEN_NATURE = re.compile(r"\bloan|\binter[- ]?corporate deposit|\bicd\b|\badvance|\binvestment", re.I)


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) < 1e18 else None


def group_of(relation: str) -> str:
    """Our group for a counterparty, from its filed relation only (a name alone, "... Enterprises Limited", never places it): GROUPS,
    first match, else "other"."""
    return next((g for g, rx in GROUPS if relation and rx.search(relation)), "other")


def kind_of(type_filed: str, nature: str = "") -> str:
    if nature and GIVEN_NATURE.search(nature):
        n = nature.lower()
        return "investment" if "invest" in n else "deposit" if ("deposit" in n or "icd" in n) else "loan_given"
    return next((k for k, rx in KINDS if rx.search(type_filed or "")), "other")


def rows_of(ctx: dict, facts: list[tuple[str, str, str]]) -> dict | None:
    """The document's related-party lines (pure, from results_xbrl.read_xbrl's contexts and facts): {"rows": [...], "unknown": bool}, or
    None when the document has no related-party context. Each row: {"party", "counterparty", "relation", "group", "type", "kind",
    "value", "approved", "opening", "closing", "nature", "given"}, values in ₹ crore."""
    lines: dict[str, dict] = {}
    for cid, name, text in facts:
        dims = [d for d in (ctx.get(cid) or {}).get("dims") or [] if RPT_AXIS.search(d[0])]
        if not dims:
            continue
        r = lines.setdefault(f"{dims[0][0]}|{dims[0][1]}", {})
        for f, rx in FIELDS.items():
            if rx.search(name) and f not in r and text:
                r[f] = text
                break
    if not lines:
        return None
    out = []
    for r in lines.values():
        cp = " ".join(str(r.get("counterparty") or "").split())[:120]
        value = _num(r.get("value"))
        if not cp or (value is None and _num(r.get("closing")) is None):
            continue
        relation = " ".join(str(r.get("relation") or "").split())[:160]
        typ = " ".join(str(r.get("type") or "").split())[:160]
        nature = " ".join(str(r.get("nature") or "").split())[:80]
        kind = kind_of(typ, nature)
        cr = (lambda k: round(_num(r.get(k)) / CRORE, 4) if _num(r.get(k)) is not None else None)   # noqa: E731
        out.append({"party": " ".join(str(r.get("party") or "").split())[:120], "counterparty": cp, "relation": relation,
                    "group": group_of(relation), "type": typ, "kind": kind, "value": cr("value"), "approved": cr("approved"),
                    "opening": cr("opening"), "closing": cr("closing"), "nature": nature,
                    "given": bool(nature and GIVEN_NATURE.search(nature)) or kind in ("loan_given", "guarantee_given")})
    out.sort(key=lambda x: -abs(x["value"] or 0.0))
    return {"rows": out, "unknown": not out}


def kept(got: dict | None) -> dict | None:
    """What the store keeps of a document's lines: the totals over all of them and the largest KEEP_ROWS (pure)."""
    if not isinstance(got, dict):
        return None
    rows = got.get("rows") or []
    return {"reader": READER, "unknown": bool(got.get("unknown")), "n": len(rows), **totals(rows), "rows": rows[:KEEP_ROWS]}


def totals(rows: list[dict]) -> dict:
    """The half-year's totals over its lines (₹ crore): every transaction's value; the promoter group's; what was given (the closing
    balance where filed, else the value); and what was given to the promoter group (pure)."""
    def given(r):
        return r["closing"] if r.get("closing") is not None else r.get("value")
    s = lambda xs: round(sum(x for x in xs if isinstance(x, (int, float))), 4)      # noqa: E731
    return {"total": s(abs(r["value"]) for r in rows if r.get("value") is not None),
            "promoter_group": s(abs(r["value"]) for r in rows if r.get("value") is not None and r.get("group") == "promoter_group"),
            "given": s(abs(given(r)) for r in rows if r.get("given") and given(r) is not None),
            "given_promoter_group": s(abs(given(r)) for r in rows if r.get("given") and r.get("group") == "promoter_group" and given(r) is not None)}


# ---------- the model's part ----------
def _label(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%b %Y")


def _fv(key: str, v, end: str, src: SourceRef, unit: str = "₹ crore", flags: list[str] | None = None) -> FigureValue | None:
    if v is None:
        return None
    return FigureValue(key=key, value=round(float(v), 2), unit=unit, currency="INR" if unit == "₹ crore" else None,
                       period=Period(label=_label(end), end=end, months=6), basis="consolidated", source=src, flags=list(flags or []))


def _months(a: str | None, b: str | None) -> int | None:
    if not a or not b:
        return None
    return max(1, round(((date.fromisoformat(b) - date.fromisoformat(a)).days + 1) / 30.44))


def half_revenue(docs: list[dict], d: dict) -> float | None:
    """The half-year's revenue from the results filings (₹ crore): the 6-month year to date of the same filing; for a 12-month one, the
    year's less the first half's (the same basis' filing six months before). None when neither is stored."""
    m = _months(d.get("ytd_start"), d.get("end"))
    rev = (d.get("ytd") or {}).get("revenue")
    if m == 6:
        return rev
    if m == 12 and rev is not None:
        h1 = next((x for x in docs if x.get("basis") == d.get("basis") and _months(x.get("ytd_start"), x.get("end")) == 6
                   and x.get("ytd_start") == d.get("ytd_start")), None)
        r1 = (h1 or {}).get("ytd", {}).get("revenue")
        return round(rev - r1, 2) if r1 is not None else None
    return None


def related_party(inputs: dict) -> tuple[RelatedParty, list[DataGap]]:
    """The model's RelatedParty from the kept results filings (inputs' "filed" part; see the module's note)."""
    from . import results_xbrl as RX
    if str(inputs.get("region") or "") != "IN":
        return RelatedParty(state="not_filed", source="related-party transactions are not filed in XBRL in this market (a US company "
                            "states them in its annual report, Item 13)", reader=READER), []
    piece = inputs.get("filed") if isinstance(inputs.get("filed"), dict) else None
    if piece is None:
        return RelatedParty(state="not_read", reader=READER, note="read with the results filings in the idle turn"), []
    if piece.get("none"):
        return RelatedParty(state="not_filed", source=str(piece["none"]), reader=READER), []
    docs = RX.docs_of(piece)
    by_end: dict[str, dict] = {}
    for d in docs:                      # consolidated where filed (Reg 23(9) is consolidated), else the standalone filing's
        if isinstance(d.get("rpt"), dict) and (d["end"] not in by_end or d.get("basis") == "consolidated"):
            by_end[d["end"]] = d
    periods, unknown = [], 0
    for end in sorted(by_end)[-KEEP_PERIODS:]:
        d = by_end[end]
        r = d["rpt"]
        if r.get("unknown"):
            unknown += 1
            continue
        src = SourceRef(kind="results_xbrl", ref=str(d.get("url") or ""), as_of=str(d.get("filed") or "")[:10] or None)
        rev = half_revenue(docs, d)
        total = r.get("total")
        rows = [RptRow(counterparty=x["counterparty"], relation=x.get("relation") or "", group=x.get("group") or "other",
                       kind=x.get("kind") or "other", type_filed=x.get("type") or "", given=bool(x.get("given")),
                       value=_fv("rpt:value", x.get("value"), end, src), closing=_fv("rpt:closing", x.get("closing"), end, src))
                for x in (r.get("rows") or [])[:RPT_ROWS]]
        periods.append(RptPeriod(period_end=end, label=_label(end), total=_fv("rpt:total", total, end, src),
                                 promoter_group=_fv("rpt:promoter_group", r.get("promoter_group"), end, src),
                                 given=_fv("rpt:given", r.get("given"), end, src, flags=["closing balance where filed, else the half-year's value"]),
                                 given_promoter_group=_fv("rpt:given_promoter_group", r.get("given_promoter_group"), end, src),
                                 revenue=_fv("rpt:revenue", rev, end, src, flags=["the half-year's revenue from the results filings"]),
                                 share_of_revenue=_fv("rpt:share_of_revenue", round(total / rev * 100, 2) if total is not None and rev else None,
                                                      end, src, unit="%", flags=["related-party transactions over the half-year's revenue"]),
                                 rows=rows, n_rows=int(r.get("n") or len(rows)), filed=str(d.get("filed") or "")[:10] or None, source_ref=src))
    gaps = []
    if unknown:
        gaps.append(DataGap(section="related_party", what=f"{unknown} half-year related-party filing{'s' if unknown != 1 else ''} not in a "
                            "shape the reader knows", why="not_read_yet"))
    halves = [d for d in docs if _months(d.get("ytd_start"), d.get("end")) in (6, 12)]
    if periods:
        state = "ok"
    elif halves and not unknown:
        state = "not_filed"             # half-year filings read, none with related-party lines in them
    else:
        state = "not_read"
        if not unknown:
            gaps.append(DataGap(section="related_party", what="related-party transactions by half-year: no half-year results filing read yet",
                                why="not_read_yet"))
    return RelatedParty(state=state, periods=periods, unit="₹ crore", reader=READER,
                        source="Reg 23(9) disclosures in the company's integrated filings with the exchange (XBRL), consolidated",
                        note="the largest lines a half-year are listed; totals are over every line filed"), gaps
