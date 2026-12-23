"""depth210: a US company's filed lines its industry's own measures are worked out from, out of the SEC's company facts (no AI, no new source:
the same document sector_metrics reads its shares from).

20 of the review's 92 companies are US ones, and their industry pages held almost nothing (JPMorgan's 0 of 20): sector_metrics reads eight
measures from a filer outside finance and none from a bank. Here the latest QUARTERS quarters are kept in the shape of an Indian results filing
(figures/results_xbrl: one record a period end, `q` and `cost` the quarter's lines, `balance` the balances at its end, `year` the fiscal
year's lines only a 10-K states), in $ million, under the same kind ("company:filed"), so figures/worked.py works the measures out by the same
rules. Read with the deck's click ("filings", reads.py) at most once an EVERY_DAYS; bounded (one JSON document, in the memory guard's turn).

A line is taken as sec.py reads it (the first of its names with a value for the period; the fourth quarter the year less nine months); a filer
in another currency, or whose facts are another registrant's, keeps none."""
from __future__ import annotations

from datetime import date, datetime, timezone

from ...data_rules import fiscal_month_end

# R211: 2 reads the quarterly reports the SEC's facts lack and dates a fiscal quarter by its month; 3 keeps the years' cash returned to
# shareholders (figures/us_returns)
READER = 3
QUARTERS = 9                     # eight quarters and the one a year before the oldest rate's average needs
EVERY_DAYS = 7
MILLION = 1e6
UNIT = "$ million"
SCHEMA = "company-filed-us/1"

STI = ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent")
RECEIVABLES = ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent")
DEBT_WITH_LEASES = ("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",)
ADS = ("AdvertisingExpense", "MarketingAndAdvertisingExpense")
LOANS = ("FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss", "LoansAndLeasesReceivableNetReportedAmount",
         "FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss", "LoansAndLeasesReceivableNetOfDeferredIncome")
PROVISION = ("ProvisionForLoanLeaseAndOtherLosses", "ProvisionForCreditLosses", "ProvisionForLoanAndLeaseLosses", "ProvisionForLoanLossesExpensed",
             "FinancingReceivableCreditLossExpenseReversal")
COSTS_NONINT = ("NoninterestExpense",)
PREMIUMS = ("PremiumsEarnedNet",)


def docs_from(facts: dict, url: str = "") -> dict[str, dict]:
    """{period end: record} of the latest QUARTERS quarters (see the module's note). Pure."""
    from ...intel import sec
    facts = sec.drop_scale_slips(facts.get("facts") or {}) if "facts" in facts else facts
    if (sec.currency(facts) or "USD") != "USD":
        return {}

    def m(v):
        return round(v / MILLION, 2) if v is not None else None
    q = lambda names: sec.quarterly(facts, names)                                  # noqa: E731
    revenue = sec.revenue(facts, "quarter")
    nii = q(sec.BANK_NII)
    flows = {"revenue": revenue, "net_income": q(sec.NET_INCOME)}
    costs = {"cost_of_sales": q(sec.COST_OF_SALES), "gross_profit": q(sec.GROSS_PROFIT), "net_interest": nii, "other_income_bank": q(sec.BANK_NONINTEREST),
             "nonint_expense": q(COSTS_NONINT), "provision": q(PROVISION), "premiums": q(PREMIUMS)}
    ends = sorted(set(revenue) | set(nii))[-QUARTERS:]
    at = lambda names: sec.instants(facts, names)                                  # noqa: E731
    debt = {**at(DEBT_WITH_LEASES), **sec._debt(facts)}
    stocks = {"debt": debt, "cash": at(sec.CASH[:1]), "current_investments": at(STI), "receivables": at(RECEIVABLES), "deposits": at(("Deposits",)),
              "advances": at(LOANS), "assets": at(("Assets",))}
    ads, sales_y = sec.flows(facts, ADS, "annual"), sec.revenue(facts, "annual")
    fye = date.fromisoformat(fiscal_month_end(max(sales_y))).month if sales_y else None
    out: dict[str, dict] = {}
    for e in ends:
        d = {"end": e, "start": None, "ytd_start": None, "basis": "consolidated", "kind": "SEC", "filed": "", "url": url, "reader": READER, "unit": UNIT,
             "q": {k: m(v[e]) for k, v in flows.items() if e in v}, "cost": {k: m(v[e]) for k, v in costs.items() if e in v},
             "balance": {k: m(v[e]) for k, v in stocks.items() if e in v}}
        if e in ads and e in sales_y:
            d["year"] = {"advertising": m(ads[e]), "revenue": m(sales_y[e])}
        if d["q"] or d["cost"]:
            d["end"] = fiscal_month_end(e, fye)        # R211: a quarter to 2 Oct is September's, as its column on the statements is
            out[d["end"]] = d
    return out


def refresh(sym: str, client=None, now: datetime | None = None, put=None) -> dict:
    """One company's lines read now and kept: {"listed", "read", "left", "kept"} (results_xbrl.refresh's answer). Raises when the SEC can't be
    reached (nothing kept)."""
    from ... import memguard
    from ...intel import sec, sector_metrics
    from . import results_xbrl
    client = client or (sector_metrics._feeds["sec"]() if sector_metrics._feeds["sec"] else None)
    if client is None:
        return {"listed": 0, "read": 0, "left": 0, "kept": False}
    now_s = (now or datetime.now(timezone.utc)).isoformat(timespec="minutes")
    cik = client.cik(sym)
    none = ""
    with memguard.heavy("company filings"):
        try:
            subs = client.submissions(cik)
        except Exception:
            subs = {}
        got = client.facts_of(cik, subs)             # R211: with the quarterly reports the SEC's company facts lack (sec.SEC.facts_of)
        facts = got.get("facts") or {}
        own = bool(got.get("filed_with") or got.get("before")) or sec.own_name(facts, subs)
        from . import us_returns
        returns = us_returns.years_from(facts or {}) if own else []            # us211: the years' dividends, buybacks and share count
        docs = docs_from(facts or {}, f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type=10-") if own else {}
        del facts, got
    if not docs:
        none = "no quarter in the SEC's company facts" if own else "the SEC's company facts are another registrant's"
    piece = {"schema": SCHEMA, "reader": READER, "listed_at": now_s, "rows": [], "docs": docs, "none": none, "returns": returns}
    return {"listed": len(docs), "read": 1, "left": 0, "kept": bool((put or results_xbrl._store_put)("US", sym, piece))}


def due(sym: str, now: datetime | None = None, piece: dict | None = None) -> bool:
    """Whether the company's lines were never read, by an earlier reader, or over EVERY_DAYS ago (the store only)."""
    from . import results_xbrl
    piece = results_xbrl.stored("US", sym) if piece is None else piece
    if not isinstance(piece, dict) or int(piece.get("reader") or 0) < READER:
        return True
    try:
        at = datetime.fromisoformat(str(piece.get("listed_at")))
    except ValueError:
        return True
    return ((now or datetime.now(timezone.utc)) - at).days >= EVERY_DAYS
