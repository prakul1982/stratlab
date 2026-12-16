"""The exchange's results filings in XBRL for the tests (cdeck3a): a made-up "Integrated Filing - Financials" document in the taxonomy's
general format (the quarter, the year to date and the instant as plain contexts; segments and related-party lines on their own axes;
the statement on audit qualifications as text), and the exchange's list rows that point at such documents.

`doc(...)` writes one document; `company(...)` a company's run of quarters (both bases, 8 quarters, the half-years with related-party
lines from tests/fake_rpt.py); `answer(request)` serves them as the fake exchange and archive. Figures are made up; element names are the
taxonomy's as the reader matches them (figures/results_xbrl.LINES, figures/rpt.FIELDS)."""
from datetime import date, timedelta
from xml.sax.saxutils import escape

import httpx

ARCHIVE = "https://nsearchives.nseindia.com/corporate/xbrl/"
CR = 10_000_000
NS = 'xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:in-bse-fin="http://www.bseindia.com/xbrl/fin/2024-12-31/in-bse-fin"'


def _ctx(cid, start=None, end=None, instant=None, axis=None, member=None):
    period = f"<xbrli:instant>{instant}</xbrli:instant>" if instant else f"<xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate>"
    dim = (f'<xbrli:scenario><xbrldi:typedMember dimension="in-bse-fin:{axis}"><in-bse-fin:Domain>{escape(member)}</in-bse-fin:Domain>'
           f'</xbrldi:typedMember></xbrli:scenario>') if axis else ""
    return (f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">500001</xbrli:identifier></xbrli:entity>'
            f'<xbrli:period>{period}</xbrli:period>{dim}</xbrli:context>')


def _fact(name, cid, v):
    if isinstance(v, (int, float)):
        num = f"{v:.0f}" if abs(v) >= 1000 else f"{v:g}"          # rupees as whole numbers; a per-share figure as it is
        return f'<in-bse-fin:{name} contextRef="{cid}" unitRef="INR" decimals="-5">{num}</in-bse-fin:{name}>'
    return f'<in-bse-fin:{name} contextRef="{cid}">{escape(str(v))}</in-bse-fin:{name}>'


def doc(symbol: str, end: str, q_start: str, ytd_start: str, basis: str = "Consolidated", q: dict | None = None, ytd: dict | None = None,
        segments: list | None = None, audit: str | None = None, rpt: list | None = None, dtd: bool = False) -> bytes:
    """One filing. `q` and `ytd`: {element name: rupees}; `segments`: [(name, revenue rupees, result rupees)]; `rpt`: fake_rpt lines."""
    parts = [_ctx("OneD", q_start, end), _ctx("YtdD", ytd_start, end), _ctx("OneI", instant=end)]
    facts = [_fact("Symbol", "OneD", symbol), _fact("NatureOfReportStandaloneConsolidated", "OneD", basis)]
    facts += [_fact(k, "OneD", v) for k, v in (q or {}).items()]
    if ytd_start != q_start:
        facts += [_fact(k, "YtdD", v) for k, v in (ytd or {}).items()]
    for i, (name, rev, res) in enumerate(segments or []):
        cid = f"Seg{i}"
        parts.append(_ctx(cid, q_start, end, axis="SegmentsAxis", member=f"Segment{i + 1}"))
        facts += [_fact("DescriptionOfReportableSegment", cid, name), _fact("SegmentRevenue", cid, rev), _fact("SegmentResult", cid, res)]
    for i, r in enumerate(rpt or []):
        cid = f"Rpt{i}"
        parts.append(_ctx(cid, ytd_start, end, axis="RelatedPartyTransactionsAxis", member=f"RPT{i + 1}"))
        facts += [_fact("NameOfTheCounterparty", cid, r["counterparty"]),
                  _fact("RelationshipOfTheCounterpartyWithTheListedEntityOrItsSubsidiary", cid, r["relation"]),
                  _fact("TypeOfRelatedPartyTransaction", cid, r["type"]), _fact("ValueOfTransactionDuringTheReportingPeriod", cid, r["value"])]
        if r.get("closing") is not None:
            facts.append(_fact("ClosingBalance", cid, r["closing"]))
        if r.get("nature"):
            facts.append(_fact("NatureOfLoansOrIntercorporateDepositsOrAdvancesOrInvestments", cid, r["nature"]))
    if audit:
        facts.append(_fact("TypeOfAuditQualification", "YtdD", audit))
    head = '<?xml version="1.0" encoding="UTF-8"?>' + ('<!DOCTYPE x [<!ENTITY a "b">]>' if dtd else "")
    return f'{head}<xbrli:xbrl {NS}>{"".join(parts)}{"".join(facts)}</xbrli:xbrl>'.encode()


def _qe(end: str) -> str:
    return date.fromisoformat(end).strftime("%d-%b-%Y").upper()


QUARTER_ENDS = ("2024-12-31", "2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30", "2026-09-30")


def _starts(end: str) -> tuple[str, str]:
    d = date.fromisoformat(end)
    q_start = date(d.year, d.month - 2, 1)
    fy = d.year if d.month > 3 else d.year - 1
    return q_start.isoformat(), date(fy, 4, 1).isoformat()


def company(symbol: str = "SUNLIT", rpt_lines=None, exceptional=(0, 0, 3, 0, 0, 5, 0, 2), audit_modified: bool = False,
            revenue_cr=(300, 320, 340, 360, 380, 400, 420, 440)) -> dict[str, bytes]:
    """{file name: document}: 8 quarters to Sep 2026 on both bases. Exceptional items (₹ crore) by quarter; the related-party lines
    (`rpt_lines(half)`, fake_rpt) in the September and March filings; the year's audited results (March) with the audit statement."""
    out = {}
    for i, end in enumerate(QUARTER_ENDS):
        q_start, y_start = _starts(end)
        months = round((date.fromisoformat(end) - date.fromisoformat(y_start)).days / 30.44)
        ytd_rev = sum(revenue_cr[max(j, 0)] for j in range(i - max(1, months // 3) + 1, i + 1))
        half_index = sum(1 for e in QUARTER_ENDS[: i + 1] if e[5:7] in ("03", "09")) - 1
        for basis in ("Consolidated", "Standalone"):
            k = 1.0 if basis == "Consolidated" else 0.8
            rev, exc = revenue_cr[i] * k, exceptional[i] * k
            q = {"RevenueFromOperations": rev * CR, "OtherIncome": 6 * CR, "Income": (rev + 6) * CR, "FinanceCosts": 12 * CR,
                 "DepreciationDepletionAndAmortisationExpense": 9 * CR, "ProfitBeforeExceptionalItemsAndTax": rev * 0.12 * CR,
                 "ExceptionalItemsBeforeTax": -exc * CR, "ProfitBeforeTax": (rev * 0.12 - exc) * CR, "TaxExpense": rev * 0.03 * CR,
                 "ProfitLossForPeriod": (rev * 0.09 - exc) * CR, "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations": 4.2}
            ytd = {"RevenueFromOperations": ytd_rev * k * CR, "ProfitLossForPeriod": ytd_rev * k * 0.09 * CR}
            half = end[5:7] in ("03", "09")
            name = f"INTEGRATED_FILING_INDAS_{symbol}_{end}_{basis[0]}.xml"
            out[name] = doc(symbol, end, q_start, y_start, basis, q, ytd,
                            segments=[("EPC contracts", rev * 0.7 * CR, rev * 0.08 * CR), ("Electric vehicles leasing", rev * 0.3 * CR, rev * 0.02 * CR),
                                      ("Unallocable", 0, -1 * CR)] if basis == "Consolidated" else None,
                            audit=(("Modified opinion: qualified" if audit_modified else "Unmodified opinion")
                                   if end[5:7] == "03" else None),
                            rpt=rpt_lines(half_index) if rpt_lines and half and basis == "Consolidated" else None)
    return out


def list_rows(symbol: str, docs: dict[str, bytes]) -> list[dict]:
    """The exchange's list rows (its own field names) for the documents."""
    out = []
    for name in docs:
        end = name.split("_")[-2]
        basis = "Consolidated" if name.endswith("_C.xml") else "Standalone"
        filed = (date.fromisoformat(end) + timedelta(days=40)).strftime("%d-%b-%Y") + " 18:30:00"
        out.append({"symbol": symbol, "qe_Date": _qe(end), "consolidated": basis, "type": "Integrated Filing- Financials",
                    "xbrl": ARCHIVE + name, "broadcast_Date": filed})
    return out


class Exchange:
    """The fake exchange: the list call and the archive's documents (records each call)."""

    def __init__(self, symbol: str, docs: dict[str, bytes]):
        self.symbol, self.docs, self.calls = symbol, docs, []
        self.http = httpx.Client(transport=httpx.MockTransport(self._archive))

    def _get(self, path, params, referer=None, circuit="main"):
        self.calls.append((path, dict(params), circuit))
        return {"data": list_rows(self.symbol, self.docs) if params.get("symbol") == self.symbol else []}

    def _archive(self, r: httpx.Request):
        name = r.url.path.rsplit("/", 1)[-1]
        self.calls.append(("archive", name))
        if name in self.docs:
            return httpx.Response(200, content=self.docs[name], headers={"content-type": "application/xml"})
        return httpx.Response(404, text="Not found")
