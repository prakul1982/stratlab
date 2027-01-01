"""US company fundamentals from the SEC's EDGAR system (free, no key): the numbers companies file in their 10-K and
10-Q reports (XBRL "company facts"), their industry (SIC code) and their list of filings.

The result has the same shape as the Indian company pages (see screener.parse), in US$ millions instead of ₹ crore,
so the deep dive, checklist, valuation and deck work on it unchanged. Two things are better than the Indian source:
capex is reported directly (no estimate) and cash is reported, so enterprise value can subtract it."""
import math
import re
import statistics
import threading
import time
from itertools import combinations
from datetime import date, timedelta
from statistics import median
from typing import NamedTuple

import httpx

from .. import data_rules
from ..data_rules import fiscal_month_end, period_label
from .. import figure_scale, old_quarters
from . import statings, us_cash
from .net import NoNumbers, Packed, SizedDict, Source, SourceError

# the SEC asks automated users to say who they are; 10 requests a second at most
UA = "StratLab research (contact@stratlab.studio)"
M = 1_000_000


# each line: the row in the company table, then the XBRL concepts that report it, best first. Companies change the
# concept they use over the years (revenue moved to the ASC 606 names in 2018), so each period takes the first that
# has a value for it. Foreign companies filing a 20-F or 40-F under IFRS use that taxonomy's names (Revenue,
# ProfitLoss...), listed after the US ones.
# Total revenue can sit under any of these, and a company may also tag just a part with one of them (contract revenue
# without the lease income a REIT or tower company earns), so for each period the largest is the top line.
TOP_LINE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet", "Revenue", "RevenueFromContractsWithCustomers")
# ...and when none of those is filed: narrower lines that are the revenue for some kinds of company (utilities,
# REITs, insurers, brokers, business development companies, miners, IFRS banks)
REVENUE_ELSE = ("RevenuesNetOfInterestExpense",      # a bank's or broker's total, before any part of it (lease income)
                "SalesRevenueGoodsNet", "SalesRevenueServicesNet", "RegulatedAndUnregulatedOperatingRevenue",
                "ElectricUtilityRevenue", "RealEstateRevenueNet", "OperatingLeaseLeaseIncome",
                "OperatingLeasesIncomeStatementLeaseRevenue", "PremiumsEarnedNet",
                "RevenuesExcludingInterestAndDividends", "GrossInvestmentIncomeOperating", "InvestmentIncomeInterestAndDividend",
                "OilAndGasRevenue", "RevenueMineralSales", "HealthCareOrganizationRevenue", "ContractsRevenue",
                "FinancialServicesRevenue", "RevenueFromSaleOfGoods", "RevenueFromRenderingOfServices",
                "InterestRevenueCalculatedUsingEffectiveInterestMethod",
                # licence and collaboration income: the only revenue many drug developers have
                "RevenueFromCollaborativeArrangementExcludingRevenueFromContractWithCustomer", "LicensesRevenue",
                "LicenseAndServicesRevenue", "TechnologyServicesRevenue",
                # advisory and investment banking fees; IFRS airlines, shipowners and telecoms name the service sold
                "RegulatedOperatingRevenue", "RegulatedOperatingRevenueGas", "RegulatedOperatingRevenueElectric",
                "InvestmentBankingRevenue", "RevenueAndOperatingIncome", "RevenueFromRenderingOfTransportServices",
                "RevenueFromRenderingOfTelecommunicationServices",
                # patent and licence royalties, hospital and clinic fees, data and consulting services, grants, gross sales and
                # home building: the only revenue line some companies tag (MS1-011)
                "RoyaltyRevenue", "HealthCareOrganizationRevenueNetOfPatientServiceRevenueProvisions", "SalesRevenueGoodsGross",
                "RevenueFromRenderingOfDataServices", "RevenueFromRenderingOfInformationTechnologyConsultingServices",
                "RevenueFromGovernmentGrants", "HomeBuildingRevenue", "ReimbursementRevenue",
                # the monthly audit's gaps (1 Nov, SECMEM 6): an oil and gas producer's sales (CRK, EP), a clinic's patient
                # fees (EHSI), advertising (GWAV), an IFRS tanker owner's freight (TRMD), milestone and grant income (JSPR,
                # MRKR) and revenue outside customer contracts (CATX)
                "OilAndGasSalesRevenue", "HealthCareOrganizationPatientServiceRevenue", "AdvertisingRevenue",
                "RevenueFromRenderingOfCargoAndMailTransportServices", "RevenueRecognitionMilestoneMethodRevenueRecognized",
                "RevenueFromGrants", "RevenueNotFromContractWithCustomer",
                # ...and miners' metal sales, an oil company's results-of-operations revenue, royalties, and IFRS "other revenue"
                # as the only line (CRCUF, XTGRF, GRVE, QNC, KZIA, PLG)
                "RevenueFromSaleOfSilver", "RevenueFromSaleOfGold", "GoldProductsAndServicesRevenue",
                "ResultsOfOperationsRevenueFromOilAndGasProducingActivities", "RevenueFromRoyalties", "OtherRevenue")
# ...and when no revenue line is tagged at all, the income statement's own arithmetic: gross profit plus the cost of
# sales, or operating profit plus total costs (each pair from the same period)
COST_OF_SALES = ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales")
GROSS_PROFIT = ("GrossProfit",)
TOTAL_COSTS = ("CostsAndExpenses",)
INSURER_COSTS = ("BenefitsLossesAndExpenses", "CostsAndExpenses")        # (an insurer's income statement totals its costs under the first)
PRETAX = ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
          "ProfitLossBeforeTax")
TAX = ("IncomeTaxExpenseBenefit", "IncomeTaxExpenseBenefitContinuingOperations", "IncomeTaxExpenseContinuingOperations")
# fix20 (the live R75 US Steel and metals deck: Metallus "EBITDA margin not stored", its 10-K giving no operating profit line and its interest
# as InterestExpenseOperating): the last one read, a lender's interest never added back (build `lender`)
# Release 262: "interest and debt expense" is the income statement's line, and "interest on debt" a note's before what is capitalised (ConocoPhillips: 855, 1,176)
INTEREST = ("InterestExpense", "InterestExpenseNonoperating", "InterestAndDebtExpense", "InterestExpenseDebt", "FinanceCosts",
            "InterestExpenseOperating")
INTEREST_DEBT = ("InterestAndDebtExpense", "InterestExpenseDebt")          # often a note's: what the borrowings alone cost
INTEREST_NET = ("InterestIncomeExpenseNonoperatingNet", "InterestIncomeExpenseNet")          # read only where the year gives the same figure under both names
# a bank's revenue when it files no total: interest and dividend income plus everything else it earns (fees)
BANK_INTEREST = ("InterestAndDividendIncomeOperating", "InterestIncomeOperating", "InterestAndFeeIncomeLoansAndLeases",
                 "InterestAndFeeIncomeLoansAndLeasesHeldInPortfolio", "RevenueFromInterest")
BANK_OTHER = ("NoninterestIncome", "FeeAndCommissionIncome")
# r58 (R58, the owner's review of the live R57.2 decks: a regional bank's revenue read as $80 m, its lease income alone, and a net
# margin of 3,152.5%; two others' fee revenue in scope of the contract-revenue standard, $1.56 bn and $1.66 bn, as their whole
# revenue): each sector's own accounting. A bank's revenue is its net interest income plus its non-interest income (its own total
# net of interest expense when it files one). A filing that reports both is a bank's, whatever narrower line named like revenue it
# also tags. Net interest income is the filed line, else interest income less interest expense. IFRS banks: net interest and net fee
# and commission income.
BANK_NET_TOTAL = ("RevenuesNetOfInterestExpense",)
BANK_NII = ("InterestIncomeExpenseNet", "InterestRevenueExpense")
BANK_NONINTEREST = ("NoninterestIncome", "FeeAndCommissionIncomeExpense")
BANK_INTEREST_COST = ("InterestExpenseOperating", "InterestExpense")
# an insurer's revenue: its total revenue, else premiums earned plus net investment income and fees and commissions. A line below its
# premiums earned is a part (a fee line in scope of the contract-revenue standard), unless it is the statement's own total (insurer_total)
INSURER_PREMIUMS = ("PremiumsEarnedNet", "InsuranceRevenue")
INSURER_INVESTMENT = ("NetInvestmentIncome", "InvestmentIncomeInterestAndDividend")
INSURER_FEES = ("InsuranceCommissionsAndFees", "InsuranceServicesRevenue")
# a lender's costs, for the arithmetic of its income statement (lender_total): the provision for loans that go bad under any of its names
LENDER_COSTS = ("NoninterestExpense",)
PROVISIONS = ("FinancingReceivableExcludingAccruedInterestCreditLossExpenseReversal", "FinancingReceivableCreditLossExpenseReversal",
              "ProvisionForLoanLeaseAndOtherLosses", "ProvisionForLoanAndLeaseLosses", "ProvisionForLoanLossesExpensed", "ProvisionForCreditLosses")
# the rent a lender takes on property it holds: beside a larger interest income it is a part (revenue)
RENTS = ("RealEstateRevenueNet", "OperatingLeaseLeaseIncome", "OperatingLeasesIncomeStatementLeaseRevenue")
NET_INCOME = ("NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "NetIncomeLossAvailableToCommonStockholdersBasic",
              "ProfitLoss", "IncomeLossFromContinuingOperations",
              "IncomeLossFromContinuingOperationsIncludingPortionAttributableToNoncontrollingInterest",
              "NetIncomeLossAvailableToCommonStockholdersDiluted", "IncomeLossFromContinuingOperationsAttributableToParent",
              "ProfitLossFromContinuingOperations", "NetIncomeLossAllocatedToLimitedPartners")
OPERATING = ("OperatingIncomeLoss", "ProfitLossFromOperatingActivities")
# the total of the operating costs: an operating result of exactly this much (a loss of every cost, nothing earned against
# it) is an income statement without sales, whatever line named like revenue the filing also tags (DATA: JSPR, NCEL, SCNI)
OPERATING_COSTS = ("OperatingExpenses", "CostsAndExpenses", "OperatingCostsAndExpenses")
# Release 236 (the outside review of the live semiconductor and biotech pages: Broadcom's EBITDA margin 52% against 59.5%, AbbVie's 25.9% against 38%):
# one definition of depreciation and amortisation for every US filer (da_lines). The first of these tags with a value was taken, and a filer whose
# cash flow statement gives depreciation and the amortisation of its acquired intangibles on two lines had only the first of them added back.
DA_TOTALS = ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet", "DepreciationAndAmortization",
             "OtherDepreciationAndAmortization")        # the last: "depreciation and amortization" beside a line of its own for acquired intangibles (AMD, Marvell)
DA_COST = ("CostDepreciationAmortizationAndDepletion", "UtilitiesOperatingExpenseDepreciationAndAmortization")      # the income statement's line, with no total above
DA_IFRS = ("DepreciationAndAmortisationExpense", "AdjustmentsForDepreciationAndAmortisationExpense")
DA_DEPRECIATION = ("Depreciation", "DepreciationNonproduction")
DA_AMORTISATION = ("AdjustmentForAmortization", "AmortizationOfIntangibleAssets")
DEPRECIATION = DA_TOTALS + DA_COST + DA_DEPRECIATION        # every line depreciation may be on: read through da_lines, never the first one held
DA_SOFTWARE = "CapitalizedComputerSoftwareAmortization1"          # added only where it is a line of the cash flow statement (Texas Instruments)
# what a filer says of amortisation it has not tagged: the next year's, as stated a year before, and the intangibles still to be written off
AMORT_EXPECTED = ("FiniteLivedIntangibleAssetsAmortizationExpenseNextTwelveMonths",)
INTANGIBLES_FINITE = ("FiniteLivedIntangibleAssetsNet",)
INTANGIBLES_IFRS = ("IntangibleAssetsOtherThanGoodwill",)
AMORT_SMALL = 0.0025           # an amortisation the filer doesn't tag, under this share of revenue: a quarter of a point of margin (Alphabet's)
AMORT_WHOLE = 0.8              # an amortisation line under this share of what the filer said a year before to expect is a part of it (Cisco's operating expense)
DA_NEAR = 0.03                 # a year's depreciation and amortisation by its quarters' lines, this near the year's own: the same lines, rounded
QUARTER_WHOLE = 0.6            # a quarter's sum under this share of a quarter of its year's holds a part of the lines only
AMORT_LIFE = 10                # years acquired intangibles are written off over, for whether an untagged amortisation can matter at all
# ...an IFRS filer that gives its depreciation and amortisation only in parts (AstraZeneca): their sum, else the cash
# flow add-back that includes impairments
DEPRECIATION_PARTS = ("DepreciationPropertyPlantAndEquipment", "DepreciationRightofuseAssets",
                      "AmortisationIntangibleAssetsOtherThanGoodwill")
DEPRECIATION_LAST = ("AdjustmentsForDepreciationAndAmortisationExpenseAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss",)
EPS = ("EarningsPerShareDiluted", "EarningsPerShareBasic", "DilutedEarningsLossPerShare", "BasicEarningsLossPerShare")
PPE = ("PropertyPlantAndEquipmentNet",
       "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
       "PropertyPlantAndEquipment", "RealEstateInvestmentPropertyNet", "OilAndGasPropertyFullCostMethodNet",
       "OilAndGasPropertySuccessfulEffortMethodNet", "MineralPropertiesNet")
EQUITY = ("StockholdersEquity", "PartnersCapital", "MembersEquity", "EquityAttributableToOwnersOfParent")
# ...or the total with the minority shareholders' part in it, less that part (see _equity)
EQUITY_TOTAL = ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                "PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest", "Equity")
MINORITY = ("MinorityInterest", "NoncontrollingInterests")
OUTSIDE = MINORITY + ("RedeemableNoncontrollingInterestEquityCarryingAmount", "RedeemableNoncontrollingInterestEquityCommonCarryingAmount",
                      "RedeemableNoncontrollingInterestEquityFairValue", "RedeemableNoncontrollingInterestEquityRedemptionValue")         # a part others own, by each name
CASH = ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash",
        "CashAndCashEquivalents")
# rel225: what a company holds in investments it can sell within a year, beside its cash (Microsoft's, Apple's, NVIDIA's are most of it); a filer that
# tags only the sum of the two has the sum less its cash
SHORT_INVESTMENTS = ("ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent")
CASH_AND_INVESTMENTS = ("CashCashEquivalentsAndShortTermInvestments",)
LONG_INVESTMENTS = ("MarketableSecuritiesNoncurrent", "LongTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent")
CFO, CFI = us_cash.OPERATING, us_cash.INVESTING
# capital spending, and which of its lines is read: us_cash.py
CAPEX = us_cash.CAPEX
# R217: what a full set of statements adds (more_lines): the balance sheet's total and the financing cash flow
ASSETS = ("Assets",)
CFF, DIVIDENDS = us_cash.FINANCING, us_cash.DIVIDENDS
# debt: long-term debt including the part due within a year, or its two halves, plus short-term borrowings
DEBT_TOTAL = ("LongTermDebt", "DebtLongtermAndShorttermCombinedAmount", "Borrowings")
DEBT_PARTS = (("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"),      # the latter: due after a year (Exxon)
              ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "DebtCurrent"))
DEBT_SHORT = ("ShortTermBorrowings", "CommercialPaper")
DEBT_FULLER = ("LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities", "DebtAndCapitalLeaseObligations")
IFRS_DEBT_LINES = ("NoncurrentPortionOfNoncurrentBondsIssued", "CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued",
                   "LongtermBorrowings", "CurrentPortionOfLongtermBorrowings", "ShorttermBorrowings")
# every concept a balance sheet's debt can sit under: a report with none of them tagged shows no debt
DEBT_ANY = DEBT_TOTAL + DEBT_PARTS[0] + DEBT_PARTS[1] + DEBT_SHORT + (
    "LongTermDebtAndCapitalLeaseObligations", "LongTermDebtAndCapitalLeaseObligationsCurrent", "LongTermNotesPayable",
    "NotesPayable", "NotesPayableCurrent", "ConvertibleNotesPayable", "ConvertibleNotesPayableCurrent", "SeniorNotes",
    "SecuredDebt", "UnsecuredDebt", "LineOfCredit", "LongTermLineOfCredit", "OtherLongTermDebt", "OtherBorrowings",
    "ShortTermBankLoansAndNotesPayable", "DebtInstrumentCarryingAmount", "FinanceLeaseLiability", "LoansPayable",
    "CurrentBorrowings", "NoncurrentBorrowings", "NotesPayableRelatedPartiesClassifiedCurrent", "DueToRelatedPartiesCurrent")
DEBT_ANY += IFRS_DEBT_LINES
# the share count when a report's cover page doesn't give one the facts can read (companies with two classes of shares
# give a count per class): the balance sheet's, else the year's diluted average
SHARES = ("CommonStockSharesOutstanding", "WeightedAverageNumberOfDilutedSharesOutstanding",
          "WeightedAverageNumberOfSharesOutstandingBasic", "NumberOfSharesOutstanding", "AdjustedWeightedAverageShares",
          "WeightedAverageShares")
# ...the shares outstanding on a balance-sheet day, every class together (no weighted averages)
SHARES_HELD = ("CommonStockSharesOutstanding", "NumberOfSharesOutstanding")

ANNUAL = ("10-K", "10-K/A", "10-KT", "10-KT/A", "20-F", "20-F/A", "40-F", "40-F/A")

# names of what the SEC lists that isn't an operating company: funds, ETFs and ETNs, commodity and crypto trusts, and
# blank-check companies (SPACs) still looking for a business
NOT_OPERATING = re.compile(r"\bETFs?\b|\bETNs?\b|\bfunds?\b|ishares|\bspdr\b|proshares|municipal|closed[- ]end|"
                           r"\btrust\b.*\b(?:income|bond|treasury|bitcoin|ether(?:eum)?|gold|silver|currency|commodit\w*)\b|"
                           r"\b(?:bitcoin|ether(?:eum)?|gold|silver|commodity)\b.*\btrust\b|"
                           r"\bacquisition (?:corp|co|company|inc|ltd|limited)\b|blank check", re.I)


def not_operating(name: str | None) -> bool:
    return bool(NOT_OPERATING.search(str(name or "")))


# a ticker's suffix that marks a preferred share, warrant, unit or right, never the common stock: AHL-PD, BAC.PRL,
# ACON-W, ALFU-U, XYZ-RT. Share classes of the common stock (BRK-A, BRK-B) are left alone.
NON_COMMON = re.compile(r"[-./](?:P[A-Z]?|PR[A-Z]?|W[A-Z]?|WT[A-Z]?|WS[A-Z]?|U|UN|R|RT|RI)$")


def non_common(t: str) -> bool:
    """A preferred share, warrant, unit or right by its ticker alone, whether or not its common stock is listed too."""
    return bool(NON_COMMON.search(str(t or "").upper()))


def price_symbol(t: str) -> str:
    """A US ticker as quote screens write it for prices: share classes and preferred series with a dash (BRK.B and
    BRK/B → BRK-B; BAC.PRL, BAC/PL and BAC-PRL → BAC-PL)."""
    t = str(t or "").upper().strip()
    t = re.sub(r"[./-]PR?([A-Z]?)$", r"-P\1", t) if re.search(r"[./-]PR?[A-Z]?$", t) else t
    return re.sub(r"[./]", "-", t)


def derived_ticker(t: str, siblings: list[str]) -> bool:
    """A preferred share, warrant, right or unit of a company whose main ticker is also listed: AHL-PD beside AHL,
    ACONW beside ACON, ALFUU beside ALFU."""
    if "-" in t or "." in t:
        return True
    return len(t) == 5 and t[-1] in "WUR" and t[:4] in siblings


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _label(end: str, fye_month: int | None = None) -> str:
    """A period's column name, as on the Indian pages: the month its year or quarter ends ("Sep 2025"); one ending in the first days of a
    month is the month before's (R211, data_rules.fiscal_month_end)."""
    return period_label(end, fye_month)


PROXY = ("DEF", "PRE")


def _facts(facts: dict, concept: str, unit: str = "USD") -> list[dict]:
    """A concept's rows from both taxonomies: a company that moved from US GAAP to IFRS (Alcon, Frontline) has the same
    concept name under each, the early years in one and the later in the other (MS1-010)."""
    out: list[dict] = []
    for ns in ("us-gaap", "ifrs-full"):
        units = ((facts.get(ns) or {}).get(concept) or {}).get("units") or {}
        if unit in units:
            out += units[unit]
            continue
        for u, rows in units.items():            # "USD/shares" for per-share numbers
            if u.startswith(unit):
                out += rows
                break
    # a proxy statement's yearly "net income" is there for a pay table, often before the other owners' share (Verizon, DaVita): not the accounts
    out = [f for f in out if not (f.get("form") or "").startswith(PROXY)]
    return _owners_rows(facts, out, unit) if concept == "NetIncomeLoss" else out


ACCOUNTS = ("ProfitLoss", "OperatingIncomeLoss", "EarningsPerShareBasic", "EarningsPerShareDiluted", "StockholdersEquity", "Assets", "IncomeTaxExpenseBenefit")


def _owners_rows(facts: dict, rows: list[dict], unit: str) -> list[dict]:
    """The shareholders' net profit as every report gave it, whichever of its lines carries it. Release 261:
    - not from the pay table of an amended annual report either, a report with no other line of the accounts (Newmark's 2021: $978 m before the other
      owners' share, for $751 m);
    - a report whose own line for the parent's part is another of the standard's (Right on Brands: its total profit is filed without the minus sign);
    - a run given again since only in the total profit, when the two were one figure in the report before (Quest Patent's 2023: $3.6 m, corrected to
      $2.3 m)."""
    kept = _lines.of[1] if getattr(_lines, "of", None) and _lines.of[0] is facts else {}
    key = ("the owners' rows", unit)
    if key in kept:
        return kept[key]
    amended = {f.get("accn") for f in rows if str(f.get("form") or "").endswith("K/A")} - {None}
    if amended:
        full = {f.get("accn") for c in ACCOUNTS for ns in ("us-gaap", "ifrs-full") for u in (((facts.get(ns) or {}).get(c) or {}).get("units") or {}).values() for f in u}
        rows = [f for f in rows if f.get("accn") not in amended or f.get("accn") in full]
    have = {(f.get("start"), f["end"], f.get("accn")): f.get("val") for f in rows}
    ours = _facts(facts, "IncomeLossAttributableToParent", unit)
    beside = [(f.get("val"), have[k]) for f in ours if (k := (f.get("start"), f["end"], f.get("accn"))) in have]
    # (only a filer whose two lines are always one figure: Flex's, before its amortisation, is another)
    ours = [f for f in ours if (f.get("start"), f["end"], f.get("accn")) not in have] if beside and all(a == b for a, b in beside) else []
    rows = rows + ours
    have.update({(f.get("start"), f["end"], f.get("accn")): f.get("val") for f in ours})
    last: dict[tuple, tuple[str, float]] = {}
    for f in rows:
        last[f.get("start"), f["end"]] = max(last.get((f.get("start"), f["end"]), ("", 0.0)), (f.get("filed") or "", f.get("val") or 0.0))
    total = _facts(facts, "ProfitLoss", unit)
    same = {(f.get("start"), f["end"]) for f in total if f.get("val") is not None and have.get((f.get("start"), f["end"], f.get("accn"))) == f["val"]}
    others = {(f.get("start"), f["end"], f.get("accn")) for c in MINORITY_PROFIT + MINORITY_PARTS for f in _facts(facts, c, unit) if f.get("val")}
    # a filer whose shareholders' part is at times another figure than the total: a total given again without the part says nothing sure of it, so the
    # period is in doubt (LifeMD's spring of 2026: -$8.9 m of the shareholders', then a total of -$8.5 m; whole_firms)
    apart = any(f.get("val") is not None and have.get((f.get("start"), f["end"], f.get("accn")), f["val"]) != f["val"] for f in total)
    beside_last = {(f.get("start"), f["end"], f.get("filed")): f.get("val") for f in total}
    unsure = kept.setdefault(("a total alone", unit), {})
    for f in total:
        k = f.get("start"), f["end"]
        if k in same and f.get("val") is not None and (f.get("filed") or "") > last[k][0] and f["val"] != last[k][1] and (*k, f.get("accn")) not in others:
            if apart and (beside_last.get((*k, last[k][0])) == f["val"] or _alike(f["val"], last[k][1])):
                continue                    # the same total as beside the shareholders' newest figure, or the same figure in rounder numbers: nothing was corrected
            rows.append(f)
            if apart:
                unsure[f["end"]] = f["val"]
    kept[key] = rows
    return rows


def flows(facts: dict, concepts: tuple, kind: str, unit: str = "USD") -> dict[str, float]:
    """{period end: value} for a flow (income, cash flow) over a year ("annual") or a quarter ("quarter").
    For each period the latest filing wins (restatements); for each period the first concept with a value wins."""
    out: dict[str, float] = {}
    for concept in concepts:
        best: dict[str, tuple[str, float]] = {}
        for f in _facts(facts, concept, unit):
            if not f.get("start") or f.get("val") is None:
                continue
            d = _days(f["start"], f["end"])
            if kind == "annual" and not (340 <= d <= 380 and f.get("form") in ANNUAL):
                continue
            if kind == "quarter" and not (80 <= d <= 100):
                continue
            filed = f.get("filed") or ""
            if f["end"] not in best or filed > best[f["end"]][0]:
                best[f["end"]] = (filed, float(f["val"]))
        if kind == "annual" and "/shares" in unit:
            best = split_adjusted(facts_rows(facts, concept, unit), best, [{**r, "of": c} for c in SHARES_BEHIND for r in facts_rows(facts, c, "shares")])
            best = split_since_year(facts, facts_rows(facts, concept, unit), _facts(facts, concept, unit), best)
        if kind == "annual" and "pershare" not in concept.lower():      # a per-share figure doesn't add up across share counts
            for end, got in split_years(_facts(facts, concept, unit)).items():
                best.setdefault(end, got)
        for end, (_, v) in best.items():
            out.setdefault(end, v)
    return out


DEP_SLACK = 1.5               # depreciation above this many times the larger of a year's revenue and operating result is a unit slip
SPLIT_MIN = 1.4                # a later annual report's per-share figure for a year this many times (or 1/this) the earlier one's
SPLIT_FIT = 0.03               # ...and within this of a split's ratio (n for m): a split restated it


def facts_rows(facts: dict, concept: str, unit: str) -> list[dict]:
    """The annual rows of one concept (as flows reads them)."""
    return [f for f in _facts(facts, concept, unit) if f.get("start") and f.get("val") is not None
            and 340 <= _days(f["start"], f["end"]) <= 380 and f.get("form") in ANNUAL]


def _split_like(r: float) -> bool:
    x = r if r >= 1 else 1 / r
    return x >= SPLIT_MIN and any(abs(x / (n / m) - 1) <= SPLIT_FIT for n in range(2, 51) for m in range(1, 5) if n / m >= SPLIT_MIN)


COUNT_NEAR = 0.05               # share counts this near are one count (a correction of a few)
COUNT_FIT = 0.002               # a share count's ratio is an odd split's to within this (Ocean Power's 1-for-6.6); else the plainest near it


def _split_of(r: float, fit: float = SPLIT_FIT) -> float:
    """The split a restated figure's ratio shows (24.99 of rounded share counts is 25 for 1): the plainest n for m near it; the ratio itself with none."""
    x = r if r >= 1 else 1 / r
    near = None if fit == SPLIT_FIT else min(((m, abs(x / (n / m) - 1), n / m) for n in range(2, 101) for m in range(1, 11)
                                              if n / m >= SPLIT_MIN and abs(x / (n / m) - 1) <= fit), default=None)
    near = near or min(((m, abs(x / (n / m) - 1), n / m) for n in range(2, 51) for m in range(1, 5) if n / m >= SPLIT_MIN and abs(x / (n / m) - 1) <= SPLIT_FIT), default=None)
    return r if near is None else near[2] if r >= 1 else 1 / near[2]


def split_adjusted(rows: list[dict], best: dict[str, tuple[str, float]], counts: list[dict] | None = None) -> dict[str, tuple[str, float]]:
    """Per-share figures for each year on the newest share basis (R10C-006). The newest filing wins for each year, but a
    year older than the newest annual report's comparatives is only in reports filed before a split, so its earnings per
    share are on the old count (a 4:1 split made 2019's 8.00 against 2020's 2.20: -16.6% a year over five years where
    the true growth was 10%). A split shows as a report restating a year that an earlier one gave, by a split's ratio:
    a figure from a report filed before it is multiplied by that ratio; one from between the last report on the old
    basis and the restating one, where the basis can't be told, is left out. `counts` (Release 261): the annual rows of the average share counts behind
    them, which say what the restating was: their own ratio is the split's (CIMG's 1-for-20 read as 21 off a loss of cents), and a count given again
    unchanged says there was none, only a corrected profit (Atlantic American's 2024: -$0.23 a share, then -$0.09)."""
    seen: dict[str, set] = {}
    for f in rows:
        seen.setdefault(f["end"], set()).add((f.get("filed") or "", float(f["val"])))
    events: dict[str, list[tuple[str, float]]] = {}       # restating filing: [(the earlier filing, ratio)]
    for vals in seen.values():
        vals = sorted(vals)
        for (f1, v1), (f2, v2) in zip(vals, vals[1:]):
            if f1 < f2 and v1 and v2 and (v1 > 0) == (v2 > 0) and _split_like(v2 / v1):
                events.setdefault(f2, []).append((f1, v2 / v1))
    moved: dict[str, list[float]] = {}                    # restating filing: how many times its own share counts are those of the report before
    by_end: dict[tuple, set] = {}
    for f in counts or ():
        by_end.setdefault((f.get("of"), f["end"]), set()).add((f.get("filed") or "", float(f["val"])))
    for vals in by_end.values():
        for (f1, v1), (f2, v2) in zip(sorted(vals), sorted(vals)[1:]):
            if f1 < f2 and v1 > 0 and v2 > 0:
                moved.setdefault(f2, []).append(v2 / v1)
    events = {f2: obs for f2, obs in events.items() if not moved.get(f2) or not all(abs(m - 1) <= COUNT_NEAR for m in moved[f2])}
    if not events:
        return best
    out: dict[str, tuple[str, float]] = {}
    for end, (filed, v) in best.items():
        k = 1.0
        for f2, obs in events.items():
            old = max(f1 for f1, _ in obs)
            if filed >= f2:
                continue
            if filed > old:
                k = None
                break
            ratios = sorted(r for _, r in obs)
            r = ratios[len(ratios) // 2]
            counted = [m for m in moved.get(f2, ()) if _split_like(m) and abs(m * r - 1) <= 0.1]
            k *= 1 / _split_of(sorted(counted)[len(counted) // 2], COUNT_FIT) if counted else _split_of(r)
        if k is not None:
            out[end] = (filed, v * k)
    return out


EPS_GOING_ON = ("IncomeLossFromContinuingOperationsPerDilutedShare", "IncomeLossFromContinuingOperationsPerBasicShare")
SHARES_BEHIND = ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic")
BASIS_NEAR = 0.35               # how near (in logs) a filing's share count must be to a basis to be read as on it: buybacks move it, a split of 1.4 more


def share_splits(facts: dict, per_share: list[dict]) -> list[tuple[str, str, float]]:
    """[(last filing on the old count, first on the new, new shares for one old)] of each split the filings themselves show: a later report restates
    a period's average share count by a split's ratio, and a per-share figure by the inverse. Oldest first."""
    def restated(rows: list[dict]) -> list[tuple[str, str, float]]:
        seen: dict[tuple, set] = {}
        for f in rows:
            if f.get("start") and f.get("val"):
                seen.setdefault((f["start"], f["end"]), set()).add((f.get("filed") or "", float(f["val"])))
        return [(a[0], b[0], b[1] / a[1]) for vals in seen.values() for a, b in zip(sorted(vals), sorted(vals)[1:]) if a[0] < b[0] and (a[1] > 0) == (b[1] > 0)]
    eps = [r for *_, r in restated(per_share)]
    # (its reports since may give the earnings from what it goes on with alone: Cardlytics, after its 1-for-10)
    eps += [r for c in EPS_GOING_ON for *_, r in restated(_facts(facts, c, f"{currency(facts) or 'USD'}/shares"))]
    out: list[list] = []
    for c in SHARES_BEHIND:
        for old, new, r in sorted(restated(_facts(facts, c, "shares"))):
            if not _split_like(r) or not any(abs(x * r - 1) <= 0.1 for x in eps):
                continue
            same = next((g for g in out if abs(g[2] / r - 1) <= 0.05 and max(g[0], old) < min(g[1], new)), None)
            if same:                                # the same split, restated for another period by another report
                same[0], same[1] = max(same[0], old), min(same[1], new)
            else:
                out.append([old, new, r])
    return [(old, new, _split_of(r, COUNT_FIT)) for old, new, r in sorted(out)]


def split_since_year(facts: dict, years: list[dict], per_share: list[dict], best: dict[str, tuple[str, float]], shares: bool = False) -> dict[str, tuple[str, float]]:
    """Release 261 (Booking's page set a year of $165.57 a share over twelve months of $9.22, after its 25-for-1 split of 2026; Amphenol's $3.34 over $2.30):
    a year's per-share figures (`shares`: share counts) on the newest count when a split came after the newest annual report and only the quarterly
    ones restate it, as split_adjusted has them once an annual report does. A year whose basis can't be told is left out. `years`: the annual rows."""
    newest = max((f.get("filed") or "" for f in years), default="")
    if not newest or not [g for g in share_splits(facts, per_share) if g[1] > newest]:
        return best
    start = {f["end"]: f["start"] for f in years}
    keyed = {(start[e], e): (filed, 1.0 if shares else v) for e, (filed, v) in best.items() if e in start}
    got = one_share_basis(facts, per_share, keyed, newest)
    return {e: (filed, best[e][1] / v if shares else v) for (_, e), (filed, v) in got.items()}


def counted_to(facts: dict, unit: str) -> str:
    """The day of the report that first counts the newest split the years' earnings a share are put on (split_since_year); "" with none since the newest
    annual report. A split the price history lists up to that day is in them already (us_long.split_factor)."""
    for c in EPS:
        years = facts_rows(facts, c, unit)
        if years:
            newest = max(f.get("filed") or "" for f in years)
            return max((g[1] for g in share_splits(facts, _facts(facts, c, unit)) if g[1] > newest), default="")
    return ""


def one_share_basis(facts: dict, rows: list[dict], latest: dict[tuple[str, str], tuple[str, float]], since: str = "") -> dict[tuple[str, str], tuple[str, float]]:
    """Per-share figures of each period on the newest share count, before any is set against another (Release 227: KLA's 10-for-1 split of 2026 made
    its June quarter 3.65 less 26.27, -$22.62 a share, and left the company with no P/E). A report filed between the last on the old count and
    the first on the new is on whichever its own share count says; with none to say, the period is left out. `since`: only splits a report filed after that
    day is the first to count."""
    splits = [g for g in share_splits(facts, rows) if g[1] > since]
    if not splits:
        return latest
    behind: dict[tuple, float] = {}
    for c in SHARES_BEHIND:
        for f in _facts(facts, c, "shares"):
            if f.get("start") and (f.get("val") or 0) > 0:
                behind.setdefault((f["start"], f["end"], f.get("filed") or ""), float(f["val"]))
    if not behind:
        return latest
    now = behind[max(behind, key=lambda k: (k[1], k[2], k[0]))]
    said: dict[tuple[str, str], dict[str, float]] = {}
    for f in rows:
        if f.get("start") and f.get("val"):
            said.setdefault((f["start"], f["end"]), {})[f.get("filed") or ""] = float(f["val"])
    for (start, end, filed), v in behind.items():
        said.setdefault((start, end, ""), {})[filed] = v

    def unmoved(filed: str, old: str) -> bool:
        """Whether a report repeats a figure of one on the old count unchanged: it doesn't count the split yet (Beyond Meat's 10-K of Apr 2026)."""
        return any(filed in by and any(d <= old and v == by[filed] for d, v in by.items()) for by in said.values())
    out: dict[tuple[str, str], tuple[str, float]] = {}
    for k, (filed, v) in latest.items():
        due = [s_ for s_ in splits if filed < s_[1]]                      # splits this report may not count yet, oldest first
        if not due:
            out[k] = (filed, v)
            continue
        late = [filed <= old or unmoved(filed, old) for old, _, _ in due]
        sure = math.prod(r for (_, _, r), x in zip(due, late) if x)          # those it can't have counted
        open_ = [r for (_, _, r), x in zip(due, late) if not x]
        bases = [sure * math.prod(open_[i:]) for i in range(len(open_) + 1)]
        if len(bases) == 1:
            out[k] = (filed, v / bases[0])
            continue
        n = behind.get((*k, filed))
        if n is None:
            continue
        near = min(bases, key=lambda b: abs(math.log(now / n / b)))
        if abs(math.log(now / n / near)) <= BASIS_NEAR:
            out[k] = (filed, v / near)
    return out


def on_one_count(facts: dict, rows: list[dict]) -> list[dict]:
    """Per-share rows of every report on the newest share count (one_share_basis, report by report), so that a split is no change of a figure."""
    if not share_splits(facts, rows):
        return rows
    out: list[dict] = []
    left = [f for f in rows if f.get("start") and f.get("val") is not None]
    while left:
        turn: dict[tuple[str, str], dict] = {}
        rest = []
        for f in left:
            k = (f["start"], f["end"])
            if k in turn:
                rest.append(f)
            else:
                turn[k] = f
        got = one_share_basis(facts, rows, {k: (f.get("filed") or "", float(f["val"])) for k, f in turn.items()})
        out += [{**turn[k], "val": v} for k, (_, v) in got.items()]
        left = rest
    return out


def split_years(rows: list[dict]) -> dict[str, tuple[str, float]]:
    """{year end: (filed, value)} for a year an annual report gives only in two parts, at a change of control: the
    predecessor's period and the successor's, back to back, together a year (R12-006: Bally's 2025 10-K gives revenue for
    1 Jan to 7 Feb 2025 and for 8 Feb to 31 Dec 2025, and no year, so its page kept 2024 as its newest year). The year is
    the two parts added, both from the same filing."""
    parts: dict[str, list[dict]] = {}
    for f in rows:
        if (f.get("start") and f.get("val") is not None and f.get("form") in ANNUAL and f.get("accn")
                and _days(f["start"], f["end"]) < 340):
            parts.setdefault(f["accn"], []).append(f)
    out: dict[str, tuple[str, float]] = {}
    for got in parts.values():
        for a in got:
            for b in got:
                gap, span = _days(a["end"], b["start"]), _days(a["start"], b["end"])
                if 1 <= gap <= 2 and 340 <= span <= 380 and b["end"] not in out:
                    out[b["end"]] = (b.get("filed") or "", float(a["val"]) + float(b["val"]))
    return out


def more_lines(facts: dict, ends: list[str], cur: str, rows: dict, lender: bool) -> dict:
    """R217 (the owner, 24 Dec, on the Excel model's empty rows): the lines of a US company's statements its page does not print, by year, out of the
    same filed figures (no read of its own), for its kept ten-year statements (company_engine/figures/us_long): {"pl", "balance", "cashflow"} of rows
    as an Indian company's tables name them. `rows`: the year dicts build has read (op: operating profit before depreciation, dep, ni, div, equity,
    debt, ppe). A line is None in a year any part of it is not filed; a lender's interest is its business, so it has none of the three interest lines."""
    def at(d: dict, e: str):
        return d[e] if e in d else next((v for k, v in d.items() if abs(_days(k, e)) <= 7), None)

    def less(a, *bs):
        return None if a is None or any(b is None for b in bs) else a - sum(bs)
    assets, cff = instants(facts, ASSETS, cur), us_cash.totals(facts, cur)[2]
    out: dict = {"pl": {}, "balance": {
        "Other Liabilities": [_mn(less(at(assets, e), rows["equity"].get(e), rows["debt"].get(e))) for e in ends],       # all but equity and borrowings
        "Other Assets": [_mn(less(at(assets, e), rows["ppe"].get(e) or 0.0)) for e in ends]},      # all but plant where it is filed (cash is in it)
        "cashflow": {"Cash from Financing Activity": [_mn(at(cff, e)) for e in ends]}}
    out["balance"] = {k: [v if v is None or v >= 0 else None for v in vs] for k, vs in out["balance"].items()}
    if not lender:
        pretax, tax, interest = before_tax(facts, "annual", cur), flows(facts, TAX, "annual", cur), interest_cost(facts, "annual", cur)
        pbt = {e: at(pretax, e) if at(pretax, e) is not None else (rows["ni"][e] + at(tax, e) if rows["ni"].get(e) is not None and at(tax, e) is not None
                                                                   else None) for e in ends}
        cost = {e: at(interest, e) for e in ends}
        out["pl"] = {"Interest": [_mn(abs(cost[e]) if cost[e] is not None else None) for e in ends], "Profit before tax": [_mn(pbt[e]) for e in ends],
                     # what the operating profit, depreciation and interest leave unexplained of the profit before tax
                     "Other Income": [_mn(pbt[e] - rows["op"][e] + rows["dep"][e] + abs(cost[e])) if pbt[e] is not None and cost[e] is not None
                                      and rows["op"].get(e) is not None and rows["dep"].get(e) is not None else None for e in ends],
                     "Tax %": [round(at(tax, e) / pbt[e] * 100, 1) if pbt[e] and pbt[e] > 0 and at(tax, e) is not None and 0 <= at(tax, e) <= pbt[e] else None
                               for e in ends]}
    out["pl"]["Dividend Payout %"] = [round(abs(rows["div"][e]) / rows["ni"][e] * 100, 1) if rows["div"].get(e) is not None and (rows["ni"].get(e) or 0) > 0
                                      else None for e in ends]
    return {t: {k: v for k, v in rs.items() if any(x is not None for x in v)} for t, rs in out.items()}


def instants(facts: dict, concepts: tuple, unit: str = "USD") -> dict[str, float]:
    """{date: value} for a balance-sheet number, latest filing winning; first concept with a value for a date."""
    out: dict[str, float] = {}
    for concept in concepts:
        best: dict[str, tuple[str, float]] = {}
        for f in _facts(facts, concept, unit):
            if f.get("start") or f.get("val") is None:
                continue
            filed = f.get("filed") or ""
            if f["end"] not in best or filed > best[f["end"]][0]:
                best[f["end"]] = (filed, float(f["val"]))
        for end, (_, v) in best.items():
            out.setdefault(end, v)
    return out


TWELVE_WEEKS = (80, 86)          # days between the first and last day of a 12-week quarter, and a little
LONG_QUARTER = 125              # ...and of the 16- or 17-week one beside it
EPS_RULE = 1                    # the version of the quarterly earnings-per-share reading a page is built with (stock_pages.eps_rule_due):
                                # 1: a year of 12- and 16-week quarters read whole, and a missing fourth quarter is the year less its other three


_lines = threading.local()       # {(concept, unit): its Line} of the company being built, read many times over in one build


def _line(facts: dict, concept: str, unit: str) -> statings.Line | None:
    """A concept as every report gave it, per-share figures on one share count; None when no report did."""
    kept = _lines.of[1] if getattr(_lines, "of", None) and _lines.of[0] is facts else {}
    if (concept, unit) in kept:
        return kept[concept, unit]
    rows = _facts(facts, concept, unit)
    shares = unit.endswith("/shares")
    kept[concept, unit] = statings.Line(on_one_count(facts, rows) if shares else rows, 0.011 if shares else statings.LEAST, not shares,
                                        average_counts(facts, rows) if shares else None) if rows else None
    return kept[concept, unit]


def average_counts(facts: dict, per_share: list[dict]) -> dict[tuple[str, str], float]:
    """{(start, end): the average shares behind the earnings a share of the period}, as last filed, on the newest share count."""
    last: dict[tuple[str, str], tuple[str, float]] = {}
    for c in SHARES_BEHIND:
        mine: dict[tuple[str, str], tuple[str, float]] = {}
        for f in _facts(facts, c, "shares"):
            if f.get("start") and (f.get("val") or 0) > 0:
                k = (f["start"], f["end"])
                mine[k] = max(mine.get(k, ("", 0.0)), (f.get("filed") or "", float(f["val"])))
        last = {**mine, **last}
    basis = one_share_basis(facts, per_share, {k: (day, 1.0) for k, (day, _) in last.items()})
    return {k: last[k][1] / v for k, (_, v) in basis.items()}


def _rounded_to(*values: float) -> float:
    """The unit figures are rounded to: the largest of a thousand to a hundred million that every one of them is a whole number of (a thousand at least)."""
    return max(u for u in (1e3, 1e4, 1e5, 1e6, 1e7, 1e8) if u == 1e3 or all(v % u == 0 for v in values))


def _rounding(units: float, *values: float) -> float:
    """How far apart figures of a sum may be for their rounding: so many of the units they are rounded to. Tens and hundreds of millions may be a small
    figure's by chance: no more than a tenth of it there."""
    unit = _rounded_to(*values)
    return units * unit if unit <= 1e6 else min(units * unit, 0.1 * max(map(abs, values)))


FILED_APART = 0.02              # a quarter filed on its own this far from what the runs of its year leave for it is in doubt


def quarterly(facts: dict, concepts: tuple, unit: str = "USD", as_given: bool = False) -> dict[str, float]:
    """{quarter end: value}. Quarterly reports give some numbers for the quarter (3 months) and others only for the
    year so far (6 and 9 months, cash flow mostly); the annual report gives 12 months. Each quarter is the year-to-date
    figure less the one before it, unless the quarter is reported on its own. First concept with a value wins.
    R211 (Costco: three quarters a year, none to August): a year of 12-week quarters has one of 16 or 17 weeks, so where a concept's own
    quarters show 12-week ones (TWELVE_WEEKS), a quarter may run to LONG_QUARTER days, and the year so far to 24 and 36 weeks.
    Release 261: a quarter worked out of two runs of the year that the filings don't show to be stated alike is left out (statings), never taken from
    another concept. `as_given`: with those in, as the newest reports leave them: what a page shows is the same either way, or it is in doubt."""
    out: dict[str, float] = {}
    barred: set[str] = set()
    for concept in concepts:
        line = _line(facts, concept, unit)
        if line is None:
            continue
        latest = {k: line.newest(k).value for k in line.runs}
        mine: dict[str, float] = {}
        unsure: set[str] = set()
        by_start: dict[str, list[tuple[str, float]]] = {}
        most = LONG_QUARTER if any(TWELVE_WEEKS[0] <= _days(*k) <= TWELVE_WEEKS[1] for k in latest) else 100
        spans = ((80, most), (160, 200), (245, 285), (340, 380)) if most > 100 else ((80, 100), (170, 195), (260, 285), (340, 380))
        for (start, end), v in sorted(latest.items(), key=lambda kv: line.newest(kv[0]).filed):          # two starts a day apart: the newer report's
            d = _days(start, end)
            if 80 <= d <= most:
                mine[end] = v
            if any(lo <= d <= hi for lo, hi in spans):
                by_start.setdefault(start, []).append((end, v))
        for start, runs in by_start.items():           # the year so far, quarter by quarter
            runs.sort()
            for (e0, v0), (e1, _) in zip(runs, runs[1:]):
                if 80 <= _days(e0, e1) <= most and e1 not in unsure:
                    v = line.less(start, e0, e1)
                    if e1 not in mine:
                        mine[e1] = v if v is not None else line.newest((start, e1)).value - v0            # (as given, in doubt)
                        if v is None:
                            unsure.add(e1)
                    elif v is not None and line.stale(e1, (start, e0), (start, e1)):
                        mine[e1] = v                 # given anew since only within the year so far (WM's depreciation of the spring of 2025)
                    elif v is not None and not unit.endswith("/shares") and \
                            abs(v - mine[e1]) > max(FILED_APART * max(abs(v), abs(mine[e1])), _rounding(1.5, v, mine[e1], v0)):
                        # the quarter filed on its own is not what the two runs leave for it: one of the three is another period's. To the last
                        # digit the figure of another period, it is that one's (Tractor Supply's quarter to Dec 2025 given as the whole year's
                        # profit); else nothing says which
                        if any((k[1] != e1 or _days(*k) >= 340) and x == mine[e1] for k, x in latest.items()):
                            mine[e1] = v
                        else:
                            unsure.add(e1)
        if unit.endswith("/shares"):
            # a filer that gives its quarters alone and never the nine months: the fourth is the year less the three filed inside it
            for (start, end), v in latest.items():
                if end in mine or end in unsure or not 340 <= _days(start, end) <= 380:
                    continue
                inside = sorted(e for e in mine if start < e < end)
                if len(inside) == 3 and all(80 <= _days(a, b) <= most for a, b in zip([start, *inside], [*inside, end])):
                    first, three = (start, inside[-1]), sum(mine[e] for e in inside)
                    of = [next((n for k, n in line.counts.items() if k[1] == e and 80 <= _days(*k) <= most), None) for e in inside]
                    if None not in of:                # their nine months, a share: over the average of their three counts
                        line.counts.setdefault(first, sum(of) / 3)
                        if abs(line.counts[first] / line.counts.get((start, end), line.counts[first]) - 1) > statings.COUNTS_MOVED:
                            three = sum(mine[e] * n for e, n in zip(inside, of)) / line.counts[first]
                    v = line.rest((start, end), first, v, three)
                    if v is not None:
                        mine[end] = v
        for end, v in mine.items():
            if as_given or end not in barred and end not in unsure:
                out.setdefault(end, v)
        barred |= unsure - set(out)
    return out


def trailing(facts: dict, concepts: tuple, unit: str = "USD", as_given: bool = False, its_year: bool = False) -> dict[str, float]:
    """{the end of the newest year so far: the twelve months to it} of the first concept that has them: the year before less its first months plus the
    same months of this year, as the newest reports state each (Release 261: Mar 2026's four quarters added up mixed a business since sold in and out)."""
    out: dict[str, float] = {}
    barred: set[str] = set()
    for concept in concepts:
        line = _line(facts, concept, unit)
        for end, (v, sure) in line.twelve_months().items() if line else ():
            if not sure and not as_given:
                barred |= {end} - set(out)
            elif end not in barred:
                out.setdefault(end, line.newest(line.year).value if its_year else v)
    return out


def reader(facts: dict, kind: str, unit: str = "USD"):
    """The way a list of concepts is read for one kind of period: "annual", "quarter" or "ttm" (the last twelve months), the last two also with
    AS_GIVEN after them: with the figures the filings leave in doubt."""
    if kind == "annual":
        return lambda cs: flows(facts, cs, "annual", unit)
    if kind.startswith("ttm"):           # beside the years: which line is the whole is told by them (NextEra's operating revenues, beside its contracts')
        return lambda cs: {**flows(facts, cs, "annual", unit), **trailing(facts, cs, unit, kind.endswith(AS_GIVEN), kind.endswith(ITS_YEAR))}
    return lambda cs: quarterly(facts, cs, unit, kind.endswith(AS_GIVEN))


AS_GIVEN = ", as given"
ITS_YEAR = ", its year"            # ...or, for the last twelve months, with the year each was worked out from in its place
def _alike(a: float | None, b: float | None, units: float = 1.5) -> bool:
    """The same figure, to what the page's are held to and to the units both are rounded to."""
    return a == b or None not in (a, b) and abs(a - b) <= max(ADDS_UP * max(abs(a), abs(b)), _rounding(units, a, b))


ADDS_UP = 0.005                 # four quarters are their year within this share of it (of the largest quarter, where gains and losses offset)


def stated_again(facts: dict, concepts: tuple, unit: str, year_end: str) -> bool:
    """Whether any of the concepts was given two ways for a run of the newest year or since (from which the last twelve months are worked out)."""
    since = (date.fromisoformat(year_end) - timedelta(days=300)).isoformat()
    return any(line.restated(since) for c in concepts if (line := _line(facts, c, unit)))


# what a deck's basis line says of them (no period in it: each printed number there names its figure)
STATED_APART_PLAIN = "Where a quarter or the last twelve months show no figure, the reports state the year and its first months on different bases, so none can be worked out."


def stated_apart_note(gone: dict[str, list[str]]) -> str:
    """What a page says of the figures left out because the filings leave them in doubt; `gone`: {"sales": the periods without it}."""
    by: dict[tuple, list[str]] = {}
    for line, periods in gone.items():
        if periods:
            by.setdefault(tuple(periods), []).append(line)
    if not by:
        return ""
    said = "; ".join(f"{' and '.join([', '.join(lines[:-1]), lines[-1]] if len(lines) > 1 else lines)} for "
                     f"{', '.join(p if p.startswith('the ') else f'the {p} quarter' for p in ps)}" for ps, lines in by.items())
    return (f"Not shown: {said}. The company's reports give these periods, or the year and the first months they are worked out from, on different bases (a "
            "business since sold, a new accounting rule or a correction), so no one figure can be given for sure.")


def quarters_in_doubt(year: dict[str, float], quarter: dict[str, float], given: dict[str, float]) -> set[str]:
    """Release 261: the ends of the quarters that aren't shown: those the filings leave in doubt (`given`: the same read with the figures in doubt in it),
    and the last of a year whose four quarters don't come to it (a part of the year stated again since, or read from another line)."""
    out = {e for e in {*quarter, *given} if not _alike(quarter.get(e), given.get(e))}
    for end in [e for e in quarter if quarter[e] is not None and e not in out]:
        y = next((e for e in year if abs(_days(e, end)) <= 10 and year[e] is not None), None)
        if y is None:
            continue
        inside = sorted(e for e in quarter if 0 < _days(e, end) <= 300 and quarter[e] is not None)
        if len(inside) < 3 or not all(75 <= _days(a, b) <= LONG_QUARTER for a, b in zip(inside, [*inside[1:], end])):
            continue
        four = [quarter[e] for e in inside[-3:]] + [quarter[end]]
        if abs(sum(four) - year[y]) > max(ADDS_UP * max(abs(year[y]), max(map(abs, four))), _rounding(2.5, year[y], *four)):
            out.add(end)
    return out


def shown_quarters(facts: dict, unit: str = "USD") -> tuple[dict[str, float], dict[str, float]]:
    """(sales, the owners' net profit) by quarter as a page shows them, without those in doubt: for whoever reads a filer's quarters beside its page."""
    _lines.of = (facts, {})
    try:
        year, quarter, given = (_results(facts, {}, unit, False, k) for k in ("annual", "quarter", "quarter" + AS_GIVEN))
    finally:
        _lines.of = None
    rev, ni = ({e: v for e, v in q.items() if v is not None and e not in quarters_in_doubt(a, q, g)} for a, q, g in list(zip(year.rows, quarter.rows, given.rows))[:2])
    return rev, ni


def twelve_months(ttm: dict[str, float], given: dict[str, float], quarter: dict[str, float], to: str | None, restated: bool) -> float | None:
    """Release 261: the last twelve months to the newest quarter (`to`): as the year and the two years so far give them (`ttm`), checked against the last
    four quarters. Where the two differ, the first stands only if something of these years was stated again (the quarters are then as first given);
    with only one of them, it stands only when nothing is in doubt. None: not shown."""
    if to is None:
        return None
    four = _ttm({e: v for e, v in quarter.items() if v is not None}, to)
    got = next((v for e, v in ttm.items() if abs(_days(e, to)) <= 10 and v is not None), None)
    doubt = not _alike(next((v for e, v in given.items() if abs(_days(e, to)) <= 10), None), got)
    if got is None:
        return None if doubt or restated else four
    if _alike(got, four, 2.5):
        return got
    return got if not doubt and (restated or four is None) else None


def revenue(facts: dict, kind: str, unit: str = "USD", two: set[str] | None = None) -> dict[str, float]:
    """{period end: revenue} for "annual", "quarter" or "ttm": the largest top-line figure filed for each period, else the
    first narrower one, else a bank's interest and other income, else the income statement's own arithmetic (gross
    profit plus cost of sales, or operating profit plus total costs). `two`: filled with the periods left out by two_totals."""
    read = reader(facts, kind, unit)
    out: dict[str, float] = {}
    seen: dict[str, list[float]] = {}
    for c in TOP_LINE:
        for end, v in read((c,)).items():
            seen.setdefault(end, []).append(v)
    # a lender's or broker's whole revenue net of interest expense beside a top-line concept that holds only a part of it: the
    # fee revenue in scope of the contract-revenue standard (lane dat57: American Express's 2025 10-K tags $41.3 bn of contract
    # revenue and $72.2 bn of revenue net of interest expense; the part made its revenue, growth and net margin wrong). It
    # counts as one more top-line figure, so the larger is the top line and a thousandfold slip is still caught
    for end, v in read(("RevenuesNetOfInterestExpense",)).items():
        if end in seen and v > 0:
            seen[end].append(v)
    cost, sums = read(COST_OF_SALES), statement_sums(read)
    for end, vs in seen.items():
        # (a total like those of the periods beside it is no slip of a thousand either: Zedge's $31.6 m, printed as $0.03 m beside a cost line of $17,000)
        like = [w for e, ws in seen.items() if e != end and abs(_days(e, end)) <= 400 for w in ws]
        out[end] = top_line(vs, cost.get(end), [v for v, _ in sums.get(end, ())] + like)
    whole = whole_line(facts, unit, read, sums, out)
    part = {end: v for end, v in out.items() if end not in whole}
    rent = {end for end, c in principal_lines(read, part).items() if c in RENTS}
    out.update(part)
    for c in REVENUE_ELSE:
        for end, v in read((c,)).items():
            if v >= 0:              # a narrower line below nil is a deduction (grants netted off research costs), not sales
                if end not in out and c in RENTS:
                    rent.add(end)
                out.setdefault(end, v)
    interest, other = read(BANK_INTEREST), read(BANK_OTHER)
    # ov r43 (KKR Real Estate Finance Trust's 2025 sales printed as $14 m, the rent of the buildings it took over, beside $435.6 m of interest on its
    # loans; Ladder Capital, Granite Point): a lender with no total filed whose rent stood for its revenue. Its interest income does, as for every
    # other mortgage lender that files no total
    for end in rent:
        if interest.get(end, 0) > out[end]:
            out[end] = interest[end]
    for end, v in interest.items():           # a bank: interest income plus fees and other income
        out.setdefault(end, v + other.get(end, 0))
    if any(c.startswith("InvestmentCompany") for c in facts.get("us-gaap") or {}):
        # an investment company (a business development company, a closed-end fund: it files the investment-company tags): its
        # revenue is its total investment income, interest and dividends from what it holds plus fees (SECMEM 6: HRZN had none
        # read for four years, though it files $77 m of interest income a year)
        both, intr, divs = read(("InvestmentIncomeInterestAndDividend",)), read(("InvestmentIncomeInterest",)), read(("InvestmentIncomeDividend",))
        fees = read(BANK_OTHER + ("FeeIncome",))
        for end in sorted(set(both) | set(intr)):
            base = both[end] if end in both else intr[end] + divs.get(end, 0)
            out.setdefault(end, base + fees.get(end, 0))
    gross, cost = read(GROSS_PROFIT), read(COST_OF_SALES)
    for end, v in gross.items():
        if end in cost and v + cost[end] > 0:        # a total of nothing or less is costs the line doesn't cover, not sales
            out.setdefault(end, v + cost[end])
    op, costs = read(OPERATING), read(TOTAL_COSTS)
    for end, v in op.items():
        if end in costs and v + costs[end] > 0:
            out.setdefault(end, v + costs[end])
    # an income statement whose operating result is its operating costs to the dollar has no sales in it: a line named like
    # revenue for that period is a note's figure, not the top line (DATA, every company: JSPR's $9 m milestone and $8.3 m
    # lease "revenue", tagged beside a loss of exactly its $36.8 m and $76.2 m of costs)
    for end, v in sector_revenue(read).items():
        out[end] = v
    for end in [*sector_below_nil(read), *(e for e, v in ifrs_lender_total(read).items() if v is None)]:
        out.pop(end, None)
    # Release 261 (Lufax's 2024 printed as CNY 8,161 m, its platform's income, for the CNY 24,513 m of total income it filed; XP's fees for its whole):
    # a line called revenue under half of the total revenue and operating income is a part of it
    whole_named = {end: v for end, v in read(("RevenueAndOperatingIncome",)).items() if out.get(end, 0.0) > 0}
    if any(out[end] < WHOLE_HALF * v for end, v in whole_named.items()):
        out.update({end: v for end, v in whole_named.items() if v > out[end]})
    if kind.startswith("ttm"):
        # sales begun since the last year have no twelve months yet, and a narrower line is not them (Oklo's interest, beside its first $3 m of sales)
        for end in set(out) - set(seen) - set(flows(facts, NET_INCOME + OPERATING, "annual", unit)):
            if any(0 < _days(k[1], end) <= 300 or k[1] == end for c in TOP_LINE if (line := _line(facts, c, unit)) for k in line.runs):
                del out[end]
    op_costs, made, before_tax = read(OPERATING_COSTS), read(NET_INCOME), [read((c,)) for c in PRETAX]
    for end in [e for e in out if out[e] and no_sales_in_statement(op, op_costs, e, made) and not _its_total(out[e], [(v, g) for v, g in sums.get(e, ())
                                                                                    if not any(e in x and abs(x[e] + op_costs[e] - v) < 0.5 for x in before_tax)])]:
        # a nil stays: it is the right figure; so does the total that the result and the costs of the same statement come to (not the profit before
        # tax and the costs, which leave the interest earned: Oklo's $29.1 m of 2025, a company with no sales yet)
        del out[end]
    apart = two_totals(facts, unit, read, sums, out)
    for end in apart:
        del out[end]
    if two is not None:
        two |= apart
    return out


def two_totals(facts: dict, unit: str, read, sums: dict[str, list[tuple[float, bool]]], out: dict[str, float]) -> set[str]:
    """Release 261, the last word on sales: the periods whose figure is not the total revenue the company filed for them, where nothing it filed says why:
    the statement's own sums don't come to the figure, nor is the difference the excise duty or a lender's interest or losses, nor the filed total a
    small part or a line of the notes. Neither is shown then: no figure is right by being the larger."""
    beside = [read((c,)) for c in EXCISE + BANK_INTEREST_COST + PROVISIONS]
    ours, wide = sector_revenue(read), read(("RevenueAndOperatingIncome",))
    near = lambda a, b: abs(a - b) <= max(ADDS_UP * max(abs(a), abs(b)), 1e5)          # noqa: E731
    left: set[str] = set()
    for c in WHOLE_LINES:
        filed = read((c,))
        for end in [e for e in filed if out.get(e) and filed[e] and not near(filed[e], out[e])]:
            v, t, said = out[end], filed[end], sums.get(end, ())
            if end in ours or wide.get(end) == v or _slipped(t, v) or any(near(x, v) for x, _ in said) or any(end in x and near(abs(t - v), abs(x[end])) for x in beside):
                continue
            its = any(not g and near(x, t) for x, g in said)
            if not its and (0 < t < WHOLE_HALF * v or _in_round_numbers(facts, c, unit, end, v)):
                continue
            left.add(end)
    for c in ("RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax"):
        left |= {end for end, t in read((c,)).items() if out.get(end) and t and not near(t, out[end]) and _total_dropped(facts, c, unit, end, out[end])}
    return left


def _total_dropped(facts: dict, concept: str, unit: str, end: str, v: float) -> bool:
    """Whether `v` is a total the filer gave up since: its newer reports give the period, and the year it is in, under `concept` alone (Intelligent Bio
    Solutions' $0.90 m of March 2025 was with its grants; the statement a year on, and the year's, say sales of $0.73 m)."""
    year = lambda c: [k[1] for k in (_line(facts, c, unit).runs if _line(facts, c, unit) else ()) if 350 <= _days(*k) <= 380 and 0 <= _days(end, k[1]) < 350]   # noqa: E731
    return (_newest_filed(facts, concept, unit).get(end, "") > _newest_filed(facts, "Revenues", unit).get(end, "9")
            and any(f["end"] == end and f.get("val") and abs(f["val"] - v) < 0.5 for f in _facts(facts, "Revenues", unit)) and bool(year(concept)) and not year("Revenues"))


def _in_round_numbers(facts: dict, concept: str, unit: str, end: str, v: float) -> bool:
    """Whether every figure the newest report of a period gives under a name is in far rounder numbers than `v`: a sentence's of the notes, not the
    statement's (X4 Pharmaceuticals' $2.8 m, for $2.879 m)."""
    day = _newest_filed(facts, concept, unit).get(end, "")
    said = [f["val"] for f in _facts(facts, concept, unit) if (f.get("filed") or "") == day and f.get("val")]
    return bool(said) and _rounded_to(*said) >= COARSER * _rounded_to(v)


# e78 (the owner's review of the live R76 REITs deck, P0: Camden Property Trust's FY2025 revenue shown as $13 m, its "fee and asset management"
# income, tagged as contract revenue, its only top-line concept; its property revenues, $1,573.5 m, are tagged as lease income, a narrower line
# read only when no top-line concept is filed): a company's principal revenue line beside a top-line figure that is a part of it. Lease income
# (ASC 842) is never in revenue from contracts with customers (ASC 606), so a top-line figure below the lease income of the same period, with no
# total revenues line filed for it, is a part; so is any top-line figure under a tenth of such a line (Triton International: Revenues of $59.5 m
# beside $1,221.5 m of leasing revenue). The period's revenue is then the income statement's own total (operating profit plus total costs) when
# it is at least that line, else that line, as filed: never a sum the filing doesn't state
PRINCIPAL = ("OperatingLeaseLeaseIncome", "OperatingLeasesIncomeStatementLeaseRevenue", "RealEstateRevenueNet",
             "RegulatedAndUnregulatedOperatingRevenue")
PRINCIPAL_RULE = 5               # the version of the rules a page's sales and profit are read by (stock_pages.revenue_part_due); 2: ov r43, sector_below_nil, insurer_total, lender_total; 3: Release 261, the total a company filed (whole_line), quarters only from figures stated alike (statings), the owners' profit; 4: Release 262, cash flow, capital spending, interest and depreciation as the newest report states them, every class of shares (us_cash, of_every_class); 5: Release 263, one calendar and one company's accounts (one_calendar, new_basis, other_accounts_since), a year's figure never a quarter's (mend_spans), a loss never a profit (owner_sign)
PART_SHARE = 0.10                # a top-line figure under this share of a principal line of its period is a part, total line or not


def principal_lines(read, out: dict[str, float]) -> dict[str, str]:
    """e78: the periods whose top-line figure in `out` is a part of the company's principal revenue line (PRINCIPAL), given that line (or the
    income statement's total, operating profit plus total costs, when it is at least the line) in place; changes `out` in place and returns
    {period end: the line it was read from}. `read` reads a tuple of concepts by period."""
    lines = {c: read((c,)) for c in PRINCIPAL}
    if not any(lines.values()):
        return {}
    total, op, costs = read(("Revenues",)), read(OPERATING), read(TOTAL_COSTS)
    done: dict[str, str] = {}
    for end, v in list(out.items()):
        best = max(((x[end], c) for c, x in lines.items() if (x.get(end) or 0) > 0), default=None)
        if best is None or v >= best[0] or not (end not in total or v < PART_SHARE * best[0]):
            continue
        whole = op[end] + costs[end] if end in op and end in costs else None
        out[end], done[end] = (whole, "operating profit plus total costs") if whole is not None and whole >= best[0] else best
    return done


def sector_revenue(read) -> dict[str, float]:
    """{period end: revenue} by the sector's own accounting (r58), for the periods a bank's or an insurer's lines are filed: a bank's
    total net of interest expense, else net interest income plus non-interest income; an insurer's premiums earned plus net investment
    income and fees, where its total revenue is missing or a part (insurer_total). `read` reads a tuple of concepts by period."""
    out: dict[str, float] = {}
    nii, nonint = read(BANK_NII), read(BANK_NONINTEREST)
    interest, cost, other = read(BANK_INTEREST), read(BANK_INTEREST_COST), no_lender(read)
    named = ifrs_lender_total(read)
    for end in set(nii) | set(interest):
        if end not in nonint or end in other or end in named:
            continue
        # (no interest expense filed: the interest income, as the bank's figure has always been read)
        net = nii[end] if end in nii else interest[end] - cost.get(end, 0.0)
        if net + nonint[end] > 0:
            out[end] = net + nonint[end]
    whole, made, before = read(BANK_NET_TOTAL), statement_total(read), read(("Revenues",))
    for end, v in whole.items():
        if end in out and end in cost and v < WHOLE_NEAR * (before.get(end, 0.0) - cost[end]):
            # Release 261 (Atlanticus' 2025 printed as $557 m for $1,968 m, beside quarters on the other footing): a line called net of interest that
            # takes far more off than the interest, its losses on the loans too, is not the revenue where the total is filed (Oportun's)
            del out[end]
            continue
        # Release 261 (Mitsubishi UFJ's 2026 printed as ¥5,991 bn for ¥6,938 bn: the total of its segments, on another footing): not where the
        # income statement's own arithmetic comes to its two parts and not to that total, nor a figure in hundreds of millions beside parts given exactly
        if end in out and v > 0 and not (abs(v - out[end]) > CLEARLY * out[end] and (_rounded_to(v) >= 1e8 > _rounded_to(out[end])
                                                                                     or abs(made.get(end, 0.0) - out[end]) <= CLEARLY / 2 * out[end])):
            out[end] = v
    for end, v in lender_total(read).items():
        if end in out:
            out[end] = v
    out.update({end: v for end, v in named.items() if v is not None})
    premiums = read(INSURER_PREMIUMS)
    if premiums:
        total = {}
        for c in TOP_LINE:
            for end, v in read((c,)).items():
                total[end] = max(total.get(end, 0.0), v)
        invest, fees, whole = read(INSURER_INVESTMENT), read(INSURER_FEES), insurer_total(read)
        for end, p in premiums.items():
            if end in out or p <= 0 or end in named:
                continue
            if end in whole and (whole[end][1] or total.get(end, 0.0) < p):
                if whole[end][0] > 0:
                    out[end] = whole[end][0]
                continue
            if total.get(end, 0.0) >= p:
                continue
            out[end] = p + max(invest.get(end, 0.0), 0.0) + max(fees.get(end, 0.0), 0.0)
    return out


def no_lender(read) -> set[str]:
    """ov r43 (LGL's 2015 printed as $0.1 m of sales for $20.7 m, Asia Pacific Wire & Cable's 2012 as $0.9 m for $462.3 m): the periods whose net
    interest and other income are lines under a maker's operating profit, not a bank's revenue: the total it filed is more than ten times the
    two (or its net interest is a cost), and no interest or loan income is filed as its own or that total is the one its income statement comes to."""
    nii, nonint, interest, total = read(BANK_NII), read(BANK_NONINTEREST), read(BANK_INTEREST[:-1]), {}
    for c in TOP_LINE:
        for end, v in read((c,)).items():
            total[end] = max(total.get(end, 0.0), v)
    sums, cost = statement_sums(read), read(BANK_INTEREST_COST)
    for end in interest.keys() - nii.keys():
        nii[end] = interest[end] - cost.get(end, 0.0)
    return {end for end in nii.keys() & nonint.keys() if total.get(end, 0.0) > 0
            and (end not in interest or any(abs(v - total[end]) <= max(TIED * total[end], TIED_LEAST) for v, _ in sums.get(end, ())))
            and (nii[end] < 0 or total[end] > 10 * (abs(nii[end]) + abs(nonint[end])))}


def lender_total(read) -> dict[str, float]:
    """ov r43 (Ally Financial's 2025 printed as $6,027 m beside the $7,914 m of total net revenue it filed, its interest read from its loans alone;
    Blackstone Mortgage Trust's as $920 m beside $552.8 m, that total filed under the name of noninterest income and its net interest income added to
    it once more): {period end: a bank's or lender's filed total net revenue} where the income statement's own arithmetic says it is that total: the
    profit before tax, the noninterest expense and the provision for bad loans come to it, and don't to the sum of the two parts. A filer whose
    noninterest income is shown so to hold its net interest income has it so in the periods next to those too (one with no provision tagged can't be
    worked out)."""
    total, nonint, nii = read(("Revenues",)), read(("NoninterestIncome",)), read(BANK_NII)
    interest, cost = read(BANK_INTEREST), read(BANK_INTEREST_COST)
    spent, lost, made = [read((c,)) for c in LENDER_COSTS], [read((c,)) for c in PROVISIONS], [read((c,)) for c in PRETAX]
    out, whole = {}, {}
    for end, non in nonint.items():
        net = nii.get(end, interest[end] - cost[end] if end in interest and end in cost else None)
        sums = [p[end] + s[end] + x for p in made if end in p for s in spent if end in s for x in [lo[end] for lo in lost if end in lo]]
        near = lambda v: any(abs(x - v) <= max(M, abs(v) * 0.005) for x in sums)          # noqa: E731
        if net is None or net <= 0:
            continue
        if non < net / 2 or near(net + non):
            whole[end] = False
        elif non == net or near(non):
            whole[end] = True
        v = total.get(end) or 0.0
        if v > 0 and not near(net + non) and near(v):
            out[end] = v
    for end, non in nonint.items():
        if any(whole.values()) and end not in out and whole.get(end, whole[min(whole, key=lambda e: abs(_days(e, end)))]):
            out[end] = non
    return out


def statement_total(read) -> dict[str, float]:
    """{period end: the profit before tax, the noninterest expense and the provision for bad loans of a lender's income statement added up}: what its
    net revenue came to, whatever line it is filed under."""
    made, spent, lost = [read((c,)) for c in PRETAX], read(LENDER_COSTS), read(PROVISIONS)
    out = {}
    for end in spent.keys() & lost.keys():
        before = next((p[end] for p in made if end in p), None)
        if before is not None:
            out[end] = before + spent[end] + lost[end]
    return out


IFRS_NII, IFRS_FEES = ("InterestRevenueExpense",), ("FeeAndCommissionIncomeExpense",)
IFRS_TOTALS = ("RevenueAndOperatingIncome", "Revenue", "GrossProfit", "OtherIncome")     # the names a bank under IFRS files its total income by
IFRS_THE_REST = ("TradingIncomeExpense", "OtherOperatingIncomeExpense")
IFRS_GROSS = ("RevenueFromInterest", "InterestRevenueCalculatedUsingEffectiveInterestMethod")
LENDER_NEAR = 0.85               # (trading and the rest can be a loss: ING's total of 2023, €18,121 m, under its €19,757 m of net interest and fees)
WITH_THE_REST = 1.5              # "revenue" this many times the net interest and the net fees isn't net of the interest paid (ING's of 2022, €30,418 m)
LENDER_LEAST = 0.10              # net interest under this share of the revenue filed is no bank's (Marex's, a broker)


def ifrs_lender_total(read) -> dict[str, float | None]:
    """Release 261 (HSBC's 2025 printed as $48,137 m of revenue for the $68,274 m of total operating income it filed, UBS's as $35,659 m for $49,573 m,
    Santander's as €55,324 m for €58,670 m: the net interest and the net fees alone, without trading and the rest): {period end: a lender's total
    income as filed under IFRS}. A line counts as that total when it is near the two parts or above them and isn't the income before the interest paid
    (NatWest's "revenue" of £30,243 m). None: no line filed by a name of the standard is (Barclays', Mitsui Sumitomo's, KB's stand under names of
    their own, which the SEC's data leaves out): the parts are not the revenue, so none is shown."""
    nii, fees, any_fee, gross = read(IFRS_NII), read(IFRS_FEES), read(("FeeAndCommissionIncome",)), read(IFRS_GROSS)
    if not nii and not (gross and (fees or any_fee)):
        return {}
    totals, filed, cost = [read((c,)) for c in IFRS_TOTALS], read(("Revenue",)), read(("InterestExpense",))
    # (its net interest not filed as a line of its own, Santander Chile's: the interest less its cost, for one whose income is mostly that)
    nii = {**{end: v - cost[end] for end, v in gross.items() if end in cost and v - cost[end] > 3 * LENDER_LEAST * filed.get(end, 0.0)}, **nii}
    out: dict[str, float | None] = {}
    for end, n in nii.items():
        if n <= 0 or end not in fees and end not in any_fee:
            continue
        if n < LENDER_LEAST * filed.get(end, 0.0):
            out[end] = filed[end]
            continue
        parts, before = n + max(fees.get(end, 0.0), 0.0), gross.get(end, 0.0)
        out[end] = next((t[end] for c, t in zip(IFRS_TOTALS, totals) if end in t and t[end] >= LENDER_NEAR * parts
                         and (c != "Revenue" or end not in fees or t[end] <= WITH_THE_REST * parts)
                         and not (before > n and t[end] >= before + PREMIUMS_NEAR * max(fees.get(end, 0.0), any_fee.get(end, 0.0), 0.0))), None)
    # Release 263: a year whose total isn't filed by name, where the four lines of it are, and came to the total of the three years before it, each filed (NatWest's 2025: 12,829 of net interest, 2,514 of net fees, 1,112 of trading and 186 of the rest, as 2024's made its 14,703)
    rest = [read((c,)) for c in IFRS_THE_REST]
    made = {end: n + fees[end] + sum(x[end] for x in rest) for end, n in nii.items() if end in fees and all(end in x for x in rest)}
    known = {end: abs(made[end] - v) <= 0.001 * abs(v) for end, v in out.items() if v and end in made}
    for end in [e for e, v in out.items() if v is None and made.get(e, 0.0) > 0]:
        last = [known[e] for e in sorted(known) if 0 < _days(e, end) <= 1130][-3:]
        if len(last) == 3 and all(last):
            out[end] = made[end]
    return out


PREMIUMS_NEAR = 0.90             # (a filed total this near the premiums earned is no fee line)


def insurer_total(read) -> dict[str, tuple[float, bool]]:
    """ov r43 (Cincinnati Financial's 2022 printed as $8,020 m of premiums and investment income beside the $6,563 m it filed, RenaissanceRe's as
    $6,894 m beside $5,060 m, Jackson Financial's Mar 2024 quarter as $772 m beside −$322 m): the periods whose filed total revenue is the income
    statement's total, its losses on investments counted in it, though it may be under the premiums earned. It is when it comes to the costs and the
    profit before tax, or is nil or less, which no part of a revenue is (both certain: True); and, unless another line is the larger, when it is near the
    premiums or one of the two isn't filed. {period end: (the total, certain)}."""
    total, premiums = read(("Revenues",)), read(INSURER_PREMIUMS)
    if not total or not premiums:
        return {}
    costs, pretax, profit, tax = [read((c,)) for c in INSURER_COSTS], [read((c,)) for c in PRETAX], read(NET_INCOME), read(TAX)
    out = {}
    for end, v in total.items():
        spent = [c[end] for c in costs if end in c]
        made = [p[end] for p in pretax if end in p] + ([profit[end] + tax.get(end, 0.0)] if end in profit else [])
        sure = v <= 0 or any(abs(a + b - v) <= max(2 * M, abs(v) * 0.02) for a in spent for b in made)
        if sure or not spent or not made or v >= PREMIUMS_NEAR * premiums.get(end, 0.0):
            out[end] = (v, sure)
    return out


def sector_below_nil(read) -> dict[str, float]:
    """ov r43 (Capitol Federal's year to Sep 2023 printed as sales of $17.6 m, "+137.4% a year" since; Horizon Bancorp's 2025 as $106.3 m): the
    periods whose bank's total is nil or less, as in a year it sells its bonds at a loss larger than its net interest income ($153.3 m less
    $171.5 m). There is no revenue to print then, to grow from or to set a profit against, and what stood in its place was a part of it: the fees
    in scope of the contract-revenue standard, or the interest before its cost. An insurer's likewise, where its filed total is nil or less (Jackson
    Financial's Jun 2025 quarter). The periods sector_revenue leaves out for that reason alone, each with its total."""
    nii, nonint, whole = read(BANK_NII), read(BANK_NONINTEREST), read(BANK_NET_TOTAL)
    interest, cost, premiums = read(BANK_INTEREST), read(BANK_INTEREST_COST), read(INSURER_PREMIUMS)
    out = {end: v for end, (v, _) in insurer_total(read).items() if v <= 0 and premiums.get(end, 0.0) > 0} if premiums else {}
    other = no_lender(read)
    for end in set(nii) | set(interest):
        if end in nonint and end not in other and (whole.get(end) or 0) <= 0:
            both = (nii[end] if end in nii else interest[end] - cost.get(end, 0.0)) + nonint[end]
            if both <= 0:
                out[end] = both
    return out


def said_below_nil(nil: dict[str, float], profit: dict[str, float], filed: dict[str, float]) -> dict[str, float]:
    """Those of sector_below_nil a page may say so of: whose total stands in a filing for that very period (`filed`), or has its costs come off it, the
    profit under it. Else the total is no period's (a last quarter worked out from a year restated for a business since sold, AIG's Dec 2022): not
    printed, and nothing said of it."""
    return {end: v for end, v in nil.items() if filed.get(end) == v or profit.get(end, v + 1) <= v}


def below_nil_note(periods: list[str], insurer: bool = False) -> str:
    """What a page says of the years and quarters with no revenue for that reason."""
    why = "total revenue, as filed, came to less than nothing (a loss on investments counts in it)" if insurer else \
        "net interest income and other income, as filed, came to less than nothing together (a loss on securities sold counts as other income)"
    return f"Revenue isn't shown for {', '.join(periods)}: {why}." if periods else ""


def no_total_note(periods: list[str]) -> str:
    """What a page says of the periods with no revenue because a bank's total income isn't in its data (ifrs_lender_total)."""
    return f"Revenue isn't shown for {', '.join(periods)}: the bank's total income isn't in the data its filings give, only its net interest income and fees, which are a part of it." if periods else ""


def either_note(periods: list[str]) -> str:
    """What a page says of the periods whose net profit is left out by owner_sign."""
    return (f"Net profit isn't shown for {', '.join(periods)}: the filing gives the shareholders a loss and the whole company a profit (or the other way round), and nothing "
            "else in it shows which is right.") if periods else ""


def two_totals_note(periods: list[str]) -> str:
    """What a page says of the periods left out by two_totals."""
    return f"Revenue isn't shown for {', '.join(periods)}: the reports give two different totals for it, and nothing in them shows which is the whole." if periods else ""


TWO_TOTALS_PLAIN = "Where a year or quarter has a profit or loss and no revenue, the reports may give two different totals for it: neither is shown then."
NO_TOTAL_PLAIN = "Where a year has a profit and no revenue, the bank's total income isn't in the data its filings give: its net interest income and fees are only a part of it."
# the same with no period in it, for a deck's basis line (each printed number there names its figure)
BELOW_NIL_PLAIN = "Where a year or quarter has a profit or loss and no revenue, its revenue as filed came to less than nothing: losses on investments and on securities sold count in it."


def revenue_basis(facts: dict, end: str, value: float, kind: str = "annual", unit: str = "USD") -> str:
    """The concept a period's revenue was read from (the first that gives exactly that figure), else "a sum of lines"."""
    read = reader(facts, kind, unit)
    for c in ALL_REVENUE + BANK_NET_TOTAL + INSURER_PREMIUMS:
        if read((c,)).get(end) == value:
            return c
    return "a sum of lines"


# r60b (R60, the owner's review of the live R59 decks: a regional bank's revenue $8.17 bn against $8.231 bn in its annual report, the
# basis of neither said; the annual report's figure is its non-GAAP "total revenue, FTE", net interest income on a fully taxable-equivalent
# basis plus noninterest income): the lines a year's revenue is read from, named, with the accounting standard, so a deck says each
# financial filer's basis. A bank's revenue here is as filed: its net interest income is never put on a taxable-equivalent basis.
BASIS_WORDS = {
    "bank_net_total": "total revenue net of interest expense, as filed",
    "bank_nii": "net interest income plus noninterest income, as filed",
    "bank_interest_net": "interest income less interest expense, plus noninterest income, as filed",
    "bank_interest": "interest income plus noninterest income, as filed (no interest expense filed)",
    "bank_total": "total net revenue, as filed",
    "interest_income": "interest income, as filed (before the interest it pays)",
    "insurer_parts": "premiums earned plus net investment income and fees, as filed",
    "line": "the filing's revenue line",
}
BANK_BASES = ("bank_total", "bank_net_total", "bank_nii", "bank_interest_net", "bank_interest")


def revenue_parts(facts: dict, end: str, value: float, unit: str = "USD") -> dict:
    """r60b: how a year's revenue (`value`, as revenue() read it for the period ending `end`) is made: {"key" (BASIS_WORDS), "words", "lines":
    [{"line", "value"} in millions], "standard" ("US GAAP" or "IFRS"), "concept" (the one line it was read from, "line" only), "fte": False for a
    US GAAP bank (as filed, not on a fully taxable-equivalent basis)}. The first reading whose lines give the figure exactly."""
    def read(cs):
        return flows(facts, cs, "annual", unit)

    def at(cs):
        return read(cs).get(end)
    ifrs = any(c in (facts.get("ifrs-full") or {}) for c in BANK_NII + BANK_NONINTEREST + INSURER_PREMIUMS + TOP_LINE)
    std = "IFRS" if ifrs and not any(c in (facts.get("us-gaap") or {}) for c in ("NetIncomeLoss", "Revenues")) else "US GAAP"
    same = lambda a: a is not None and abs(a - value) <= 0.5          # noqa: E731  (to the unit filed)
    nii, nonint, interest, cost = at(BANK_NII), at(BANK_NONINTEREST), at(BANK_INTEREST), at(BANK_INTEREST_COST)
    net_total = at(BANK_NET_TOTAL)

    nonint_word = "net fee and commission income" if at(("FeeAndCommissionIncomeExpense",)) == nonint and at(("NoninterestIncome",)) is None \
        else "noninterest income"

    def out(key, lines, **kw):
        return {"key": key, "words": BASIS_WORDS[key].replace("noninterest income", nonint_word),
                "lines": [{"line": n, "value": _mn(v)} for n, v in lines], "standard": std,
                **({"fte": False} if key in BANK_BASES and std == "US GAAP" else {}), **kw}
    if same(ifrs_lender_total(read).get(end)):
        return out("bank_total", [("total income", value)])
    if nonint is not None and (nii is not None or interest is not None):
        if same(lender_total(read).get(end)):
            return out("bank_total", [("total net revenue", value)])
        if same(net_total):
            return out("bank_net_total", [("total revenue net of interest expense", net_total)])
        if nii is not None and same(nii + nonint):
            return out("bank_nii", [("net interest income", nii), (nonint_word, nonint)])
        if interest is not None and cost is not None and same(interest - cost + nonint):
            return out("bank_interest_net", [("interest income", interest), ("interest expense", -cost), (nonint_word, nonint)])
        if interest is not None and same(interest + nonint):
            return out("bank_interest", [("interest income", interest), (nonint_word, nonint)])
    prem = at(INSURER_PREMIUMS)
    if prem is not None:
        inv, fees = max(at(INSURER_INVESTMENT) or 0.0, 0.0), max(at(INSURER_FEES) or 0.0, 0.0)
        if same(prem + inv + fees):
            return out("insurer_parts", [("premiums earned", prem)] + ([("net investment income", inv)] if inv else [])
                       + ([("fees and commissions", fees)] if fees else []))
    concept = revenue_basis(facts, end, value, "annual", unit)
    if concept in BANK_INTEREST:
        return out("interest_income", [("interest income", value)], concept=concept)
    return out("line", [("revenue", value)], concept=concept)


def reconcile_financial(facts: dict, subs: dict | None, unit: str, rev: dict, ni: dict, kind: str) -> list[str]:
    """A bank's or an insurer's revenue checked against its net profit before any margin is worked out (r58): a net profit above the
    revenue (a net margin above 100%) means the revenue was read from a part, so that period's revenue is withheld (no margin is
    made from it) and the error names the line it came from. The total its income statement comes to is no part and stays (ov r43: MGIC's 2015, a
    tax gain above it; White Mountains', a business sold). Returns those errors; changes `rev` in place."""
    fam = financial_filer(facts, subs)
    errors: list[str] = []
    above = sorted(e for e in rev if e in ni and rev[e] > 0 and ni[e] > rev[e]) if fam else []
    sums = statement_sums(reader(facts, kind, unit)) if above else {}
    for end in [e for e in above if not _its_total(rev[e], sums.get(e, ())) and not (fam == "insurer" and _its_lines(facts, e, rev[e], kind, unit))]:
        if kind == "annual":
            errors.append(f"{_label(end)}: a {fam}'s net profit {ni[end] / M:,.1f} is above its revenue {rev[end] / M:,.1f}, read "
                          f"from {revenue_basis(facts, end, rev[end], kind, unit)}; the {fam}'s own revenue lines are not filed for it, so its revenue is withheld")
        del rev[end]
    return errors


def financial_filer(facts: dict, subs: dict | None = None) -> str | None:
    """"bank" or "insurer" when the filing reports a bank's or an insurer's lines (or its SEC industry code says so), else None."""
    sic = str((subs or {}).get("sic") or "")
    names = set((facts.get("us-gaap") or {})) | set((facts.get("ifrs-full") or {}))
    if names & set(BANK_NII) and names & set(BANK_NONINTEREST) or sic in BANK_SIC:
        return "bank"
    if names & set(INSURER_PREMIUMS) and not _few_premiums(facts) or sic[:3] in ("631", "632", "633", "635", "636", "641"):
        return "insurer"
    return None


FEW_PREMIUMS = 0.03              # premiums never over this share of the year's revenue are a sideline (or a claim paid to it), and no insurer's


def _few_premiums(facts: dict) -> bool:
    """Release 263: whether the insurance lines filed are next to nothing beside the revenue of every year that has both (Namib Minerals, a gold mine whose 2025 sales of
    $82.6 m went unshown as "an insurer's", for $0.2 m tagged as insurance revenue; Deere's 0.7%)."""
    def years(names):
        out: dict[tuple[str, str], float] = {}
        for ns in ("us-gaap", "ifrs-full"):
            for c in names:
                for unit, rows in ((facts.get(ns) or {}).get(c) or {}).get("units", {}).items():
                    for f in rows:
                        if f.get("start") and 340 <= _days(f["start"], f["end"]) <= 380:
                            out[unit, f["end"]] = max(out.get((unit, f["end"]), 0.0), abs(float(f["val"] or 0)))
        return out
    premiums, sales = years(INSURER_PREMIUMS), years(("Revenues", "Revenue", "RevenueFromContractWithCustomerExcludingAssessedTax"))
    shares = [v / sales[k] for k, v in premiums.items() if sales.get(k)]
    return bool(shares) and max(shares) <= FEW_PREMIUMS


SCALE_SLIP = (1e3, 1e6)          # a figure tagged in thousands or millions too many (lane n2: Tigo Energy's 2025 10-K)


def _slipped(big: float, small: float) -> bool:
    """Whether `big` is `small` times a thousand or a million, to within half a percent: one figure filed at the wrong scale."""
    return small > 0 and any(abs(big / small / k - 1) < 0.005 for k in SCALE_SLIP)


def top_line(values: list[float], cost: float | None = None, sums: list[float] | None = None) -> float:
    """A period's top line from the figures its top-line concepts give: the largest (a part can be tagged alone, never more than the
    whole), except one that is another of them times a thousand or a million (lane n2, the outside review of the live R33 decks: Tigo
    Energy's 10-K tags RevenueFromContractWithCustomerExcludingAssessedTax at $103,536 million beside Revenues of $103.5 million, and a
    $57 m company showed $103.5 bn of revenue), or one more than 500 times the period's cost of sales whose thousandth part is 1 to 20
    times it (the same slip with no second concept to show it). Not one that the income statement's own sums (`sums`: statement_sums) are near:
    ov r43, CenterPoint Energy's 2025 printed as $9.4 m, for the $9,357 m it filed beside a $4 m line of cost of sales."""
    sound = lambda v: any(v / 3 <= x <= v * 3 for x in sums or ())          # noqa: E731
    vs = sorted((v for v in values if v is not None), reverse=True)
    if not vs:
        return 0.0
    for v in vs:
        if any(_slipped(v, w) for w in vs if w < v):
            continue
        if cost and cost > 0 and v > 500 * cost and 1 <= v / 1e3 / cost <= 20 and not sound(v):
            return v / 1e3
        return v
    return vs[-1]


def statement_sums(read) -> dict[str, list[tuple[float, bool]]]:
    """ov r43: {period end: what the income statement's own arithmetic says its first line comes to}: the operating profit and the total costs, the
    profit before tax and the total costs (or an insurer's benefits and expenses), the gross profit and the cost of sales (True: a company may take
    that profit off its sales alone, its other revenues beside them). A result that is the costs with a minus sign says there were no sales, not a
    total."""
    out: dict[str, list[tuple[float, bool]]] = {}
    op, gross = read(OPERATING), read(GROSS_PROFIT)
    made = [op] + [read((c,)) for c in PRETAX]
    spent = [read((c,)) for c in dict.fromkeys(INSURER_COSTS + OPERATING_COSTS)]
    # Release 261: ...and the profit before tax without the gains and losses outside the operations (Ares: $5,601 m of total revenues, printed as the
    # $4,756 m of a note), and an operating profit with its operating costs and its cost of sales on two lines
    beside, running = read(("NonoperatingIncomeExpense",)), read(OPERATING_COSTS[:1])
    made += [{end: v - beside[end] for end, v in m.items() if end in beside} for m in made[1:]]
    costs = [read((c,)) for c in COST_OF_SALES]
    spent += [{end: v + running[end] for end, v in x.items() if end in running and v > 0} for x in costs]
    for a, b, g in [(m, s, False) for m in made for s in spent] + [(gross, x, True) for x in costs]:
        for end in a.keys() & b.keys():
            if b[end] > 0 and abs(abs(a[end]) - b[end]) >= 0.5:
                out.setdefault(end, []).append((a[end] + b[end], g))
    return out


TIED, TIED_LEAST = 0.0002, 2000  # a figure this near a sum of the statement's lines (or within two thousand: each line is rounded) is that sum
CLEARLY, FAR = 0.01, 0.05        # ...or nearly it, a hedge or a line rounded apart, where the larger figure is this far from every sum
WHOLE_NEAR = 0.75                # a filed total at least this share of a larger line of the same report is the total after a deduction, not a part
WHOLE_HALF = 0.50
COARSER = 100
WHOLE_LINES = ("Revenues", "Revenue", "RegulatedAndUnregulatedOperatingRevenue")        # the total revenue line of each taxonomy
EXCISE = ("ExciseAndSalesTaxes", "ExciseTaxes")


def _its_total(v: float, sums) -> bool:
    """Whether a figure is what the income statement comes to by its result and its costs (not by a gross profit alone)."""
    return any(not g and abs(x - v) <= max(TIED * abs(v), TIED_LEAST) for x, g in sums)


INSURER_LINES = (("InvestmentIncomeNet", "NetInvestmentIncome", "InvestmentIncomeInterestAndDividend"), ("FeeIncome", "InsuranceCommissionsAndFees"),
                 ("GainLossOnInvestments", "RealizedInvestmentGainsLosses"), ("OtherIncome",))


def _its_lines(facts: dict, end: str, v: float, kind: str, unit: str) -> bool:
    """Release 263: whether an insurer's revenue is its premiums and the other lines of it added up (Kestrel's 2025: 12.673 of premiums, 8.343 on investments, 6.076 of
    fees and 6.957 of gains are its 34.049, though a gain on a business bought left the year's profit above it)."""
    at = lambda c: flows(facts, (c,), kind, unit).get(end)          # noqa: E731
    sums = {at(c) for c in INSURER_PREMIUMS} - {None}
    for names in INSURER_LINES:
        sums |= {x + y for x in sums for y in {at(c) for c in names} - {None}}
    return any(abs(x - v) <= max(TIED * abs(v), TIED_LEAST) for x in sums)


def _newest_filed(facts: dict, concept: str, unit: str) -> dict[str, str]:
    """{period end: the day of the newest report that gives the concept for a flow ending then}."""
    out: dict[str, str] = {}
    for f in _facts(facts, concept, unit):
        if f.get("start") and f.get("val") is not None and (f.get("filed") or "") > out.get(f["end"], ""):
            out[f["end"]] = f["filed"]
    return out


def whole_line(facts: dict, unit: str, read, sums: dict[str, list[tuple[float, bool]]], out: dict[str, float]) -> set[str]:
    """ov r43 (every US company read against the total it filed): the largest top-line figure is not always the total. Contract revenue is above it where
    losses on hedges come off (Williams 2025: $14,899 m printed for $11,950 m; EQT, Antero, Southern), sales before excise duty are (Boston Beer:
    $2,087 m for $1,965 m; Philip Morris), and so is a year's first figure once a business is sold and the year stated again (Huntsman's 2017). The
    figure that comes to the income statement's own sums stands where the largest doesn't; a filed total stays when only the gross profit speaks
    against it, unless excise duty is the difference (Dillard's sales are not all of its revenue; Molson Coors' are, before duty). Where no sum is
    filed, the total revenue line stands when it comes from a newer report than the larger figure, or from the same one and is near it; a much smaller
    one there is a part named so (General Mills'), unless the same filer's total stood in another year (Vistra's 2021, its hedges a third of it). A lender's revenue net of the interest it pays is left as it is: its
    larger filed total is before that cost. Release 265: a maker's net line that a sum of the statement proved in one period stands in its others where the gross profit and the
    cost come to it (Borealis Foods' 2024: $27.7 m after discounts, for the $29.1 m before them). Changes `out` in place; returns the periods whose figure one of these settled."""
    lines = {c: read((c,)) for c in TOP_LINE + BANK_NET_TOTAL + WHOLE_LINES[2:]}
    lender = {end for c in BANK_INTEREST + BANK_NONINTEREST for end in read((c,))}
    lines = {c: {end: v for end, v in x.items() if c not in BANK_NET_TOTAL or end not in lender} for c, x in lines.items()}
    excise, days, done, later, total_stood = read(EXCISE), {}, set(), {}, False
    net_stood, net_later = False, {}

    def newest(cs, end):
        for c in cs:
            days.setdefault(c, _newest_filed(facts, c, unit))
        return max((days[c].get(end, "") for c in cs), default="")

    def apart(v, end, gross=True):          # how far a figure is from the nearest of the sums, as a share of it
        far = min((abs(x - v) for x, g in sums.get(end, ()) if gross or not g), default=None)
        if far and abs(v) >= 1e9 and _rounded_to(v) >= 1e8:          # a note's figure in tenths of a billion is near a sum by chance (NextEra's $25.9 bn)
            return max(far / abs(v), 2 * CLEARLY)
        return 1.0 if far is None or not v else 0.0 if far <= max(TIED * abs(v), TIED_LEAST) else far / abs(v)
    for end, v in list(out.items()):
        # a line net of interest far below the total takes more than interest off (Oportun: losses on its loans too), and is not the one basis of all years
        have = {c: x[end] for c, x in lines.items() if end in x and x[end] != v and (c not in BANK_NET_TOTAL or x[end] >= WHOLE_NEAR * v)}
        largest = [c for c, x in lines.items() if x.get(end) == v]
        off = apart(v, end)
        if v <= 0 or not off:
            # a figure that comes only to a gross profit and its cost may be one of several businesses (Triton: the containers it sells, beside $1.2 bn of rent)
            whole = apart(v, end, gross=False)
            done |= {end} if v > 0 and (not whole or not any(x > v / WHOLE_HALF for x, g in sums.get(end, ()) if not g)) else set()
            continue
        if not have or not largest:
            continue

        def stands(c, x):
            if x <= 0 or apart(x, end) and not (apart(x, end) <= CLEARLY and off >= FAR):
                return False
            return not set(largest) & set(WHOLE_LINES) or not apart(x, end, gross=False) or newest([c], end) > newest(largest, end) \
                or abs(v - x - excise.get(end, 0.0)) <= max(TIED * v, TIED_LEAST)
        sound = sorted((apart(x, end), i, x) for i, (c, x) in enumerate(have.items()) if stands(c, x))
        net = next((x for c, x in have.items() if c in BANK_NET_TOTAL and 0 < x < v and not apart(x, end)), None)
        if sound:
            out[end] = sound[0][2]
            done.add(end)
            net_stood |= out[end] == net
            continue
        if net is not None:
            net_later[end] = net
        total = next(((c, have[c]) for c in WHOLE_LINES if 0 < have.get(c, 0) < v
                      and not (newest([c], end) == newest(largest, end) and _in_round_numbers(facts, c, unit, end, v))), None)
        if total is None:
            continue
        mine, theirs = newest([total[0]], end), newest(largest, end)
        if mine > theirs or mine == theirs and total[1] >= WHOLE_NEAR * v:
            out[end] = total[1]
            done.add(end)
            total_stood |= mine == theirs
        elif mine == theirs and total[1] >= WHOLE_HALF * v:
            later[end] = total[1]
    if total_stood:
        out.update(later)
        done |= set(later)
    if net_stood:
        out.update(net_later)
        done |= set(net_later)
    return done


def no_sales_in_statement(op: dict[str, float], costs: dict[str, float], end: str, profit: dict[str, float] | None = None) -> bool:
    """Whether the period's operating result is its operating costs to the dollar (a loss of all of them; or the same figure
    filed without its minus sign: SCNI's 2023 20-F), so its income statement earned nothing against them: no sales. A year with a profit (`profit`)
    whose costs were filed as its operating result (or the other way) had some (ov r43: VICI Properties' $1,226 m of 2020, Hallador's $635 m of
    2023 were not printed)."""
    c = costs.get(end) or 0
    return end in op and c > 0 and abs(abs(op[end]) - c) < 0.5 and not (op[end] > 0 and ((profit or {}).get(end) or 0) > 0)


CURRENCY_NAMES = {"CAD": "Canadian dollars", "EUR": "euros", "GBP": "British pounds", "BRL": "Brazilian reais",
                  "JPY": "Japanese yen", "CNY": "Chinese yuan", "ARS": "Argentine pesos", "AUD": "Australian dollars",
                  "CHF": "Swiss francs", "MXN": "Mexican pesos", "INR": "Indian rupees", "HKD": "Hong Kong dollars",
                  "KRW": "South Korean won", "TWD": "Taiwan dollars", "SEK": "Swedish kronor", "DKK": "Danish kroner",
                  "NOK": "Norwegian kroner", "ILS": "Israeli shekels", "CLP": "Chilean pesos", "COP": "Colombian pesos",
                  "PEN": "Peruvian soles", "ZAR": "South African rand", "IDR": "Indonesian rupiah", "PHP": "Philippine pesos",
                  "SGD": "Singapore dollars", "NZD": "New Zealand dollars", "TRY": "Turkish lira", "RUB": "Russian roubles"}


def currency(facts: dict) -> str | None:
    """The currency a company's results are filed in, when it isn't US dollars (a foreign filer, mostly under IFRS):
    the unit of its latest annual revenue or profit. A stray old figure in another unit (a few years' profit once filed
    in Canadian dollars) or an interim figure in dollars beside euro annual results doesn't change it."""
    latest: dict[str, str] = {}              # unit -> the latest year end it is given for, in an annual report
    seen: set[str] = set()
    for ns in ("ifrs-full", "us-gaap"):
        for concept in TOP_LINE + NET_INCOME:
            for unit, rows in (((facts.get(ns) or {}).get(concept) or {}).get("units") or {}).items():
                if not re.fullmatch(r"[A-Z]{3}", unit):
                    continue
                seen.add(unit)
                for f in rows:
                    if f.get("start") and f.get("form") in ANNUAL and 340 <= _days(f["start"], f["end"]) <= 380:
                        latest[unit] = max(latest.get(unit, ""), f["end"])
    if latest:
        best = max(latest, key=lambda u: (latest[u], u != "USD"))     # a tie: the filer's own currency, not the translation
        return None if best == "USD" else best
    other = sorted(seen - {"USD"})
    return other[0] if other and "USD" not in seen else None


def _accns(facts: dict, concepts: tuple, unit: str = "USD") -> set[str]:
    """The filings (accession numbers) that tag any of these concepts, for any period."""
    return {f["accn"] for c in concepts for f in _facts(facts, c, unit) if f.get("accn")}


def _accns_for(facts: dict, concepts: tuple, end: str, unit: str = "USD", instant: bool = False) -> set[str]:
    """The annual reports that give one of these concepts for the year ending `end` (a flow over about a year, or
    with `instant` a balance on that day)."""
    out = set()
    for c in concepts:
        for f in _facts(facts, c, unit):
            if f.get("end") != end or f.get("form") not in ANNUAL or not f.get("accn"):
                continue
            if instant and not f.get("start") or not instant and f.get("start") and 340 <= _days(f["start"], end) <= 380:
                out.add(f["accn"])
    return out


def _not_in_report(facts: dict, have: tuple, missing: tuple, end: str, unit: str, instant: bool = False,
                   that_year: bool = False) -> bool:
    """True when the annual reports that give `have` for the year ending `end` tag none of `missing` at all, for any
    period: the line isn't in the statements (no revenue, no capex, no debt), rather than tagged in a way not read.
    `that_year`: none of `missing` for that year, though they may for others (revenue in the year before, a dash in
    this one: a drug developer whose partner's payments stopped)."""
    reports = _accns_for(facts, have, end, unit, instant)
    tagged = _accns_ending(facts, missing, end, unit) if that_year else _accns(facts, missing, unit)
    return bool(reports) and not reports & tagged


def _accns_ending(facts: dict, concepts: tuple, end: str, unit: str = "USD") -> set[str]:
    """The filings that tag any of these concepts for a period ending on `end`, of any length: a report that gives only
    the last quarter's revenue (a filer whose year's total was tagged with the wrong start date) does have a revenue
    line, though no full-year figure can be read from it."""
    return {f["accn"] for c in concepts for f in _facts(facts, c, unit) if f.get("end") == end and f.get("accn")}


# a concept named like revenue that isn't on our lists (an airline's passenger transport, a telecom's services)
REVENUE_NAME = re.compile(r"Revenue|Sales|Turnover", re.I)
NOT_REVENUE_NAME = re.compile(r"Cost|Deferred|Receivable|Payable|Liabilit|Tax|ProForma|Percent|Concentration|Unearned|Proceeds|"
                              r"Payments|Increase|Decrease|Contract(Asset|Liab)|Allowance|Unbilled|Reserve|Gain|Loss|Expense|"
                              r"Marketing|Commission|Rebate|Return|Discount|Impair|Repurchase|Related|Segment|Geograph|EquityMethod|Disposal|Sublease|"
                              # cash received, dividends and interest earned on cash: not sales (SECMEM 6: CMND's dividend income,
                              # GELS's cash receipts, NEXM's interest made years without sales look like years with them)
                              r"Receipts|ClassifiedAs|Dividend|InterestRevenue|InterestIncomeOn|FairValue", re.I)


def _revenue_like_accns(facts: dict, end: str, unit: str = "USD") -> set[str]:
    """The filings that tag any concept named like revenue for a period ending on `end`, listed or not."""
    out = set()
    for ns in ("us-gaap", "ifrs-full"):
        for concept, body in (facts.get(ns) or {}).items():
            if REVENUE_NAME.search(concept) and not NOT_REVENUE_NAME.search(concept):
                out |= {f["accn"] for f in ((body.get("units") or {}).get(unit) or []) if f.get("end") == end and f.get("start") and f.get("accn")}
    return out


def _sales_above_nil(facts: dict, end: str, unit: str = "USD") -> bool:
    """Whether any revenue-like concept (listed or named like revenue; a gross profit or a cost of sales above nil too: there
    is no cost of sales without sales) has a full-year figure above nil for the year ending `end`."""
    for ns in ("us-gaap", "ifrs-full"):
        for concept, body in (facts.get(ns) or {}).items():
            if concept in ALL_REVENUE or (REVENUE_NAME.search(concept) and not NOT_REVENUE_NAME.search(concept)):
                for f in ((body.get("units") or {}).get(unit) or []):
                    if (f.get("end") == end and f.get("start") and 340 <= _days(f["start"], end) <= 380
                            and f.get("val") and float(f["val"]) > 0):
                        return True
    return False


def _sales_named(facts: dict, end: str, unit: str = "USD") -> bool:
    """Whether a concept named like revenue or sales that we don't read has a full-year figure above nil for the year ending
    `end`: a line of the income statement to add to our lists, not one the company keeps out of the data."""
    for ns in ("us-gaap", "ifrs-full"):
        for concept, body in (facts.get(ns) or {}).items():
            if REVENUE_NAME.search(concept) and not NOT_REVENUE_NAME.search(concept) and concept not in ALL_REVENUE:
                for f in ((body.get("units") or {}).get(unit) or []):
                    if (f.get("end") == end and f.get("start") and 340 <= _days(f["start"], end) <= 380
                            and f.get("val") and float(f["val"]) > 0 and f.get("form") in ANNUAL):
                        return True
    return False


def _own_cash_line(facts: dict, concept: str, end: str, unit: str = "USD") -> bool:
    """Whether a concept is a line of the cash flow statement alone: the quarterly reports around `end` give it for the year so far (6 and 9
    months) and never for the quarter, which is how a cash flow statement is filed; a note or the income statement gives the quarter too."""
    so_far, quarter = set(), set()
    for f in _facts(facts, concept, unit):
        if f.get("start") and abs(_days(end, f["end"])) <= 330:
            d = _days(f["start"], f["end"])
            if 150 <= d <= 290:
                so_far.add(f["end"])
            elif 80 <= d <= LONG_QUARTER:
                quarter.add(f["end"])
    return bool(so_far) and not so_far & quarter


def _yearly_filings(facts: dict, concepts: tuple, unit: str, signed: bool = False) -> dict[str, list[dict[str, float]]]:
    """{year end: [{concept: value} of each annual report that gives the year, the newest first]}: lines are only ever set against each other as one
    report files them (a year restated for a business sold, AT&T's 2020, has a new total beside an old amortisation). Costs, so without their sign, unless `signed`."""
    got: dict[str, dict[tuple, dict[str, float]]] = {}
    for c in concepts:
        rows = _facts(facts, c, unit)
        for f in rows:
            if f.get("start") and f.get("val") is not None and f.get("form") in ANNUAL and 340 <= _days(f["start"], f["end"]) <= 380:
                got.setdefault(f["end"], {}).setdefault((f.get("filed") or "", f.get("accn") or ""), {})[c] = float(f["val"]) if signed else abs(float(f["val"]))
        for end, (filed, v) in split_years(rows).items():
            if not any(c in lines for lines in got.get(end, {}).values()):
                got.setdefault(end, {}).setdefault((filed, ""), {})[c] = v if signed else abs(v)
    return {e: [by[k] for k in sorted(by, reverse=True)] for e, by in got.items()}


def _of_one_basis(reports: list[dict[str, float]]) -> dict[str, float]:
    """One year's lines: the newest report's, with those only an older one gives where the lines both give agree (nothing was restated between)."""
    out = dict(reports[0]) if reports else {}
    for r in reports[1:]:
        both = [c for c in r if c in out]
        if both and all(abs(r[c] - out[c]) <= 0.02 * max(out[c], 1.0) for c in both):
            out = {**r, **out}
    return out


def _written_round(part: float, whole: float) -> bool:
    """Whether a figure is one of a sentence in a note ("amortization was $3.6 billion") beside one filed to the million."""
    return part % 1e8 == 0 and whole % 1e8 != 0


def _amort_line(lines: dict[str, float]) -> str | None:
    """The year's amortisation of intangibles: the cash flow statement's add-back, unless the intangibles' own line is more than a rounding above it."""
    a, b = (lines.get(c) for c in DA_AMORTISATION[:2])
    if a is not None and (b is None or b <= a * 1.1):
        return DA_AMORTISATION[0]
    return DA_AMORTISATION[1] if b is not None else None


DA_SLIP = 10                    # a depreciation this many times the whole's is filed in another unit


def da_lines(facts: dict, unit: str = "USD") -> tuple[dict[str, tuple[float, tuple]], dict[str, str], dict[str, dict[str, bool]]]:
    """({year end: (depreciation and amortisation, the concepts added)}, {year end: why the filed lines can't settle it}, {total concept: {year end:
    whether it holds the amortisation of intangibles}}). US GAAP filers.

    One definition for every filer: the total where the filer gives one that holds the amortisation of its intangibles, else depreciation (or the
    total that leaves it out) plus that amortisation. A total tagged for a part of the company is passed over for the larger one (McDonald's
    457 of 2,199). A plant's depreciation and the amortisation of intangibles never overlap, so a total under the two of them together is not one:
    Entegris's 188 is depreciation alone (188) with 190 of amortisation on the line below. With depreciation not filed on its own, two lines of the
    cash flow statement add up and a note's figure is inside the total, else the nearest year that has all three says; else a total is a total.
    Never added: amortisation of debt costs, contract costs, content, leases and policy acquisition costs, none of which is in these lists."""
    reports = _yearly_filings(facts, DEPRECIATION + DA_AMORTISATION + (DA_SOFTWARE,), unit)
    if not reports:
        return {}, {}, {}
    expected, finite = instants(facts, AMORT_EXPECTED, unit), instants(facts, INTANGIBLES_FINITE, unit)
    sales = revenue(facts, "annual", unit)
    year = {e: _of_one_basis(rs) for e, rs in reports.items()}

    def dep_of(e: str) -> float | None:
        return next((year[e][c] for c in DA_DEPRECIATION if c in year[e]), None)

    def small(v: float, e: str) -> bool:
        return bool(sales.get(e)) and v <= AMORT_SMALL * sales[e]

    def stated(e: str, before: bool) -> float | None:
        """The amortisation the filer expected of the year, stated a year before; or of the year after, stated at this one's end."""
        return next((v for d, v in expected.items() if (340 <= _days(d, e) <= 380 if before else abs(_days(d, e)) <= 10)), None)
    shown: dict[str, dict[str, bool]] = {}
    for e, x in year.items():
        a, d = _amort_line(x), dep_of(e)
        for t in DA_TOTALS + DA_COST:
            if a and d and x[a] > 0 and t in x:
                shown.setdefault(t, {})[e] = x[t] - d >= 0.5 * x[a]

    def side_by_side(t: str, a: str, e: str) -> bool:
        """Whether every annual report that gives the total gives the amortisation too, in the last year three reports cover: a cash flow statement
        repeats its lines for three years, a note's figure is dropped after two (Boeing's)."""
        ys = [y for y in year if y <= e and sum(t in r_ for r_ in reports[y]) >= 3]
        return not ys or all(a in r_ for r_ in reports[max(ys)] if t in r_)
    made: dict[str, tuple[float, tuple]] = {}
    why: dict[str, str] = {}
    interims = any(f.get("start") and _days(f["start"], f["end"]) < 300 for c in DA_TOTALS for f in _facts(facts, c, unit))
    for e, x in sorted(year.items()):
        d, a = dep_of(e), _amort_line(x)
        dn = next((c for c in DA_DEPRECIATION if c in x), None)
        aside = x[a] if a else 0.0
        own = (DA_SOFTWARE,) if x.get(DA_SOFTWARE) and _own_cash_line(facts, DA_SOFTWARE, e, unit) else ()        # on the cash flow statement by itself
        t = max((c for c in DA_TOTALS if c in x), key=lambda c: x[c], default=None)
        if t is None and d is None:
            t = max((c for c in DA_COST if c in x), key=lambda c: x[c], default=None)
        if t and not x[t] and d:               # Release 263: a total of nil in the report that gives the depreciation is a tag's slip (Rime's 2024: 0, over 0.03 given under two names)
            cs = (dn,) if not aside or abs(d - aside) <= 0.001 * d else (dn, a)
            made[e] = (sum(x[c] for c in cs), cs)
            continue
        if t and d and d > DA_SLIP * x[t] and sum(abs(x.get(c, 0.0) - x[t]) <= 0.001 * x[t] for c in DA_TOTALS + DA_COST) > 1:
            made[e] = (x[t], (t,))           # a note's depreciation in the wrong unit beside a total given twice (Borealis Foods: 38.6 and 2.3)
            continue
        if t and d and x[t] < 0.98 * d and (t == DA_TOTALS[3] or not _own_cash_line(facts, t, e, unit)):
            if aside and abs(d - x[t] - aside) <= 0.02 * d:              # the line called depreciation is the two together (Rime: 0.25, of 0.01 and 0.24)
                made[e] = (d, (dn,))
                continue
            t = None                     # "other" depreciation, or a note's total, under the company's own: a part of it (Solstice's 24 of 191)
        if t and aside and d is not None:
            if x[t] >= 0.9 * (d + aside):
                made[e] = (x[t], (t,))
                continue
            if x[t] - d > 0.2 * aside:                                   # (Fiserv, Global Payments)
                why[e] = "the filed total holds some of the amortisation of acquired intangibles and not all of it"
                continue
            cs = (t, a)
        elif t:
            if not aside:
                holds = True
            elif x[t] < aside or 1.25 * aside < x[t] < (stated(e, True) or 0.0) and aside < AMORT_WHOLE * stated(e, True):       # (Cisco's 800, with 1,037 expected and 313 given)
                holds = False
            elif (_written_round(aside, x[t]) or not side_by_side(t, a, e)
                  or any(abs(x[t] - aside - x[c]) <= 0.01 * x[t] for c in DA_TOTALS if c in x and c != t)):          # (or it is the two lines filed: VTEX's 3.26, of 1.10 and 2.16)
                holds = True
            elif _own_cash_line(facts, a, e, unit) and _own_cash_line(facts, t, e, unit):
                holds = False
            elif not shown.get(t) and not interims and not small(aside, e):          # no quarterly reports to tell the cash flow statement's lines from a note's (Alibaba's depreciation, 34,963)
                why[e] = "a filed total doesn't say whether it holds the amortisation of acquired intangibles filed beside it"
                continue
            else:
                holds = shown[t][min(shown[t], key=lambda y: abs(_days(y, e)))] if shown.get(t) else True
            if holds:
                left = stated(e, True)
                if not aside and d and left and x[t] - d < 0.5 * left and not small(left, e):
                    why[e] = "the filed total is depreciation alone, and the amortisation of acquired intangibles is not filed"
                else:
                    made[e] = (x[t], (t,))
                continue
            cs = (t, a)
        elif d is not None and aside:
            cs = (dn, a) + own
        elif d is not None:
            left = stated(e, True)
            left = left if left is not None else finite.get(e, 0.0) / AMORT_LIFE
            if a is None and left and not own and not small(left, e):
                why[e] = "depreciation is filed and the amortisation of acquired intangibles is not"
            else:
                made[e] = (d + sum(x[c] for c in own), (dn,) + own)
            continue
        else:
            if not small(aside, e):
                why[e] = "the amortisation of intangibles is filed and depreciation is not"
            continue
        # an amortisation line for a part of the company (Cisco's operating expense, with as much again in its cost of sales): far under what the
        # filer expected of the year and of the next one
        first = reports[e][-1].get(a, aside)
        said = [v for v in (stated(e, True), stated(e, False)) if v]
        if said and all(first < AMORT_WHOLE * v and not small(v - first, e) for v in said):
            why[e] = "the amortisation of acquired intangibles is filed for a part of the company only"
        else:
            made[e] = (sum(x[c] for c in cs), cs)
    return made, why, shown


def _da_quarters(facts: dict, unit: str = "USD", kind: str = "quarter") -> dict[str, float]:
    """{quarter end: depreciation and amortisation} (or of the last twelve months, `kind` "ttm") by the year's own definition (da_lines): the lines the quarterly report gives that add up to it,
    whichever tags it uses, and none where they hold a part of it only."""
    made, why, shown = da_lines(facts, unit)
    if not made:
        return {}
    read, n = reader(facts, kind, unit), 1 if kind.startswith("ttm") else 4
    kept = {c: {e: abs(v) for e, v in read((c,)).items()} for c in DEPRECIATION + DA_AMORTISATION + (DA_SOFTWARE,)}
    years = sorted(set(made) | set(why))
    out: dict[str, float] = {}
    for e in {e for rows in kept.values() for e in rows}:
        y = next((y for y in years if y >= e), years[-1])
        if y not in made or _days(e, y) > 400:
            continue
        whole, cs = made[y]
        x = {c: rows[e] for c, rows in kept.items() if e in rows}
        if (whole == 0 or not x):
            continue
        a, d = _amort_line(x), next((x[c] for c in DA_DEPRECIATION if c in x), None)
        aside = (x[a] if a else 0.0) or (x.get(DA_SOFTWARE, 0.0) if DA_SOFTWARE in cs else 0.0)
        got = [sum(x[c] for c in cs)] if all(c in x for c in cs) else []
        for t in DA_TOTALS:
            if t in x:
                holds = shown[t][min(shown[t], key=lambda z: abs(_days(z, y)))] if shown.get(t) else True
                got += [x[t]] if holds or not aside and cs == (t,) else [x[t] + aside] if aside else []
                if not holds and aside and x[t] + aside > 1.5 * whole / n:
                    got.append(x[t])                     # a quarterly report from before the total was cut in two lines (AMD's of 2023)
        if d is not None and aside:
            got.append(d + aside)
        before = next((made[z][0] for z in reversed(years) if z < y and z in made), whole)
        got = [v for v in got if v > 0 and v >= QUARTER_WHOLE * min(whole, before) / n]          # (a year with a large acquisition late in it: Palo Alto's 2026)
        if got and all(c in x for c in cs) and got[0] == sum(x[c] for c in cs):
            out[e] = got[0]                              # the year's own lines, all of them filed (Release 261: Starbucks' 432, its shops' part 401 beside it)
        elif got:
            out[e] = min(got, key=lambda v: abs(math.log(v / (whole / n))))
    return out


def _da_trailing(facts: dict, unit: str, kind: str) -> dict[str, float]:
    """Release 262: the last twelve months' depreciation and amortisation: what the quarterly reports' lines add since the year, on the year's own figure. AMD's
    quarters name the amortisation as its note does, and the note's year is 2,300 for the statement's 2,254: the sum of its parts was 46 too much."""
    got, began = _da_quarters(facts, unit, kind.replace(ITS_YEAR, "")), _da_quarters(facts, unit, "ttm" + ITS_YEAR)
    made = da_lines(facts, unit)[0]
    if not got or not made:
        return got
    year, whole = max(made), made[max(made)][0]
    for e in [e for e in got if 0 < _days(year, e) < 300 and e in began]:
        if abs(began[e] - whole) <= DA_NEAR * whole:          # the same lines as the year's, to the note's rounding
            got[e], began[e] = got[e] - began[e] + whole, whole
    return began if kind.endswith(ITS_YEAR) else got


def _depreciation(facts: dict, kind: str, unit: str = "USD") -> dict[str, float]:
    """{period end: depreciation and amortisation}, always a positive cost: some companies tag the cash flow add-back
    with a minus sign (AES). A US GAAP filer's by da_lines' one definition, left out where its filed lines can't settle it. An IFRS filer giving
    only the parts has them added up, else the add-back with impairments."""
    read = reader(facts, kind, unit)
    out = {e: v for e, (v, _) in da_lines(facts, unit)[0].items()} if kind == "annual" else _da_trailing(facts, unit, kind) if kind.startswith("ttm") else _da_quarters(facts, unit, kind)
    for e, v in read(DA_IFRS).items():
        out.setdefault(e, abs(v))
    parts = [read((c,)) for c in DEPRECIATION_PARTS]
    gap = _parts_missing(facts, unit)
    for e in parts[0]:                        # plant's depreciation at least, with the rest that is given
        if not any(abs(_days(e, y)) <= 366 for y in gap):
            out.setdefault(e, sum(abs(x.get(e, 0)) for x in parts))
    dep, amort = read(("DepreciationExpense",)), read(("AmortisationExpense",))     # or all depreciation in one (TSMC)
    for e, v in dep.items():
        out.setdefault(e, abs(v) + abs(amort.get(e, 0)))
    for e, v in read(DEPRECIATION_LAST).items():
        out.setdefault(e, abs(v))
    return out


def pretax_names(facts: dict, unit: str = "USD") -> tuple:
    """Release 262: PRETAX with the name a filer's quarterly reports use first, where its newest annual report gives two (Axis Capital: with and without its
    share of associates' profit, and its quarters without), so that the year, its quarters and the last twelve months are of one line."""
    last = max((rs for rs in _yearly_filings(facts, PRETAX, unit).items()), default=None)
    if last is None or len(last[1][0]) < 2:
        return PRETAX
    inside = [c for c in PRETAX if any(f.get("start") and f["end"] > last[0] and _days(f["start"], f["end"]) < 300 for f in _facts(facts, c, unit))]
    return PRETAX if PRETAX[0] in inside or not inside else (*inside, *(c for c in PRETAX if c not in inside))


def before_tax(facts: dict, kind: str, unit: str = "USD") -> dict[str, float]:
    """{period end: profit before tax} (pretax_names). Release 263: a loss filed without its minus sign is put right: a year whose profit before tax is its whole
    loss turned over, by a filer whose older report gives one such year with the sign it had (Mixed Martial Arts: 20.6, and -20.6 a year before)."""
    line = reader(facts, kind, unit)(pretax_names(facts, unit))
    if kind != "annual":
        return line
    filed, total = (_yearly_filings(facts, c, unit, signed=True) for c in (PRETAX, PROFIT_TOTAL))
    turned = [e for e, v in line.items() if v and any(t and abs(v + t) <= 0.001 * abs(v) for t in (total.get(e) or [{}])[0].values())]
    if any(abs(line[e] + v) <= 0.001 * abs(v) for e in turned for rep in filed.get(e, [])[1:] for v in rep.values() if v):
        for e in turned:
            line[e] = -line[e]
    return line


def interest_cost(facts: dict, kind: str, unit: str = "USD") -> dict[str, float]:
    """{period end: the interest a company paid on what it owes}. Release 262: a year from the newest annual report that gives it, under the name that report has
    for it (Western Digital's 2023: 312, then 310 once its flash business had left); a quarter and the last twelve months by the name the newest year has."""
    reports = _yearly_filings(facts, INTEREST, unit)
    nets = _yearly_filings(facts, INTEREST_NET, unit, signed=True)
    # Release 265: a cost filed below nil beside the same amount as net interest income is that income, not a cost: the report's next line is (Finance of America's 2024:
    # -16.7 as the one and 16.7 as the other, 41.4 on its debt)
    for e, signed in (_yearly_filings(facts, INTEREST, unit, signed=True) if nets else {}).items():
        income = {v for v in (nets.get(e) or [{}])[0].values() if v > 0}
        for c in [c for c, v in signed[0].items() if v < 0 and -v in income and any(x in reports[e][0] for x in INTEREST if x not in (c, INTEREST[-1]))]:
            reports[e][0].pop(c)
            reports[e][0].pop(INTEREST[-1], None)          # (what its loans cost is in its revenue already: the report keeps the two apart)

    def net(e: str) -> dict[str, float]:
        """{name: what was paid beyond the interest received} in the newest report of a year."""
        return {c: -v for c, v in (nets.get(e) or [{}])[0].items() if v < 0}

    def name(e: str) -> str:
        x, (a, b) = reports[e][0], INTEREST[:2]
        first = b if x.get(b, 0.0) > x.get(a, 0.0) and a in x else next(c for c in INTEREST if c in x)      # (Jones Soda: a loan's 0.02 in a note, 0.41 in all)
        if first in INTEREST_DEBT and x.get(INTEREST[-1], 0.0) > x[first]:
            first = INTEREST[-1]          # a lender's whole interest, which the name "interest expense" gave before (Hercules Capital's 77.5; 67.6 is its notes' own)
        # a cost under what is left of it after the interest received is a note's part of it (Quest Patent: 0.08 on one loan, a line "interest expense" of 0.41)
        left = max((c for c, v in net(e).items() if v > 1.05 * x[first]), key=net(e).get, default=first)
        return first if left == first else next((c for c in INTEREST if x.get(c, 0.0) >= net(e)[left]), left)          # (Ashland: 4 in one line, 61 in another, 40 net)
    if kind == "annual":
        out = {e: abs(v) for e, v in flows(facts, INTEREST, kind, unit).items()}
        return {**out, **{e: {**rs[0], **net(e)}[name(e)] for e, rs in reports.items()}}
    read = reader(facts, kind, unit)
    if not reports:
        return read(INTEREST)
    last = max(reports)
    first = name(last)
    if first in INTEREST_NET:
        return {e: -v for e, v in read((first,)).items() if v < 0}
    same = tuple(c for c, v in ((nets.get(last) or [{}])[0]).items() if abs(v) == reports[last][0][first])
    return {e: abs(v) for e, v in read((first,) + same + tuple(c for c in INTEREST if c != first)).items()}

def _parts_missing(facts: dict, unit: str) -> dict[str, str]:
    """{year end: why} of an IFRS filer that tags its plant's depreciation and not the amortisation of the intangibles it has (Novartis: 1,227 of depreciation
    for a year of about 5,000 with its amortisation): adding back a part would understate its EBITDA."""
    if facts.get("us-gaap") and not facts.get("ifrs-full"):
        return {}
    plant, amort, whole = (flows(facts, cs, "annual", unit) for cs in (DEPRECIATION_PARTS[:1], DEPRECIATION_PARTS[2:] + ("AmortisationExpense",), DA_IFRS + DEPRECIATION_LAST))
    held, sales = instants(facts, INTANGIBLES_IFRS, unit), revenue(facts, "annual", unit)
    return {e: "depreciation is filed and the amortisation of intangible assets is not" for e in plant
            if e not in amort and e not in whole and held.get(e, 0.0) / AMORT_LIFE > AMORT_SMALL * abs(sales.get(e) or 0.0)}


def ebitda_note(facts: dict, op_a: dict, eb_a: dict, op_q: dict, eb_q: dict, unit: str = "USD") -> tuple[list[str], str | None]:
    """(the year ends with an operating profit and no EBITDA because the filed lines can't settle its depreciation and amortisation, the page's
    sentence on them or on the latest quarters alone; None when every one is settled)."""
    why = {**_parts_missing(facts, unit), **da_lines(facts, unit)[1]}
    out = sorted(e for e in op_a if op_a[e] is not None and eb_a.get(e) is None and e in why)
    if out:
        whys = list(dict.fromkeys(why[e] for e in out[-4:]))
        return out, (f"EBITDA and its margin aren't shown for {', '.join(_label(e) for e in out[-4:])}: in the company's structured filings "
                     f"{'; '.join(whys)}, so adding back only what is filed would understate it.")
    last = sorted(op_q)[-4:]
    if last and eb_a.get(max(op_a, default="")) is not None and any(op_q[e] is not None and eb_q.get(e) is None for e in last):
        return [], ("EBITDA for the latest quarters and the last twelve months isn't shown: the quarterly reports don't give all of the "
                    "depreciation and amortisation that the annual report does.")
    return [], None


def _equity(facts: dict, unit: str = "USD") -> dict[str, float]:
    """{date: the shareholders' equity}: the owners' own, else the total less the minority shareholders' part. A total
    whose minority part isn't given on that day, from a company whose minority part was large when it last was
    (Brookfield: three quarters of its equity), is left out rather than shown several times too big."""
    out = instants(facts, EQUITY, unit)
    total, minority = instants(facts, EQUITY_TOTAL, unit), instants(facts, MINORITY, unit)
    for d, v in total.items():
        if d in out:
            continue
        if d in minority:
            out[d] = v - minority[d]
            continue
        before = [x for x in sorted(minority) if x < d and x in total]
        if not before or abs(minority[before[-1]]) <= 0.05 * abs(total[before[-1]]):
            out[d] = v
    return out


def _debt(facts: dict, unit: str = "USD") -> dict[str, float]:
    total = instants(facts, DEBT_TOTAL, unit)
    parts = [instants(facts, p, unit) for p in DEBT_PARTS]
    short = instants(facts, DEBT_SHORT, unit)
    out = {}
    for d in set(total) | set(parts[0]) | set(parts[1]) | set(short):
        base = total.get(d)
        halves_ = parts[0].get(d, 0) + parts[1].get(d, 0)
        # R211: a "LongTermDebt" smaller than the part due after a year is a line of a note, not the whole (Marriott's: $23 million of $16.8 billion)
        if (base is None or d in parts[0] and base < parts[0][d]) and (d in parts[0] or d in parts[1]):
            base = halves_
        if base is None and d not in short:
            continue
        out[d] = (base or 0) + short.get(d, 0)
    # R211: the long-term debt stated with leases or with everything due, where the lines above miss most of it (Chevron tags only the part due
    # within a year each quarter: $0.7 billion of $32.8 billion); and a date with the short-term part alone, of a filer that has long-term
    # debt, is not its debt: left out, never printed as if it were all
    fuller = [instants(facts, (c,), unit) for c in DEBT_FULLER]
    for x in fuller:
        for d, v in x.items():
            if out.get(d, 0) < v / 2:
                out[d] = v
    long = set(total) | set(parts[0]) | set().union(*fuller)
    out = {d: v for d, v in out.items() if d in long or not long}
    # an IFRS filer: its borrowings in two halves, else bonds and loans line by line (TSMC)
    halves = [instants(facts, (c,), unit) for c in ("NoncurrentBorrowings", "CurrentBorrowings")]
    lines = [instants(facts, (c,), unit) for c in IFRS_DEBT_LINES]
    for d in set(halves[0]) | set(halves[1]):
        out.setdefault(d, halves[0].get(d, 0) + halves[1].get(d, 0))
    for d in set().union(*lines):
        out.setdefault(d, sum(x.get(d, 0) for x in lines))
    return out


def _mn(v: float | None) -> float | None:
    return round(v / M, 2) if v is not None else None


def newest_balance(facts: dict, unit: str, debt: dict, cash: dict, equity: dict, year_end: str | None = None) -> dict | None:
    """rel225: {"at", "debt", "cash", "short_term_investments", "equity"} at the newest balance sheet date that states equity and cash, in millions
    (latest_figures.balance_now). The borrowings are that date's, else the newest stated within a year before it, dated `debt_at`. None when no
    date from the latest year's end (`year_end`) on states both: Brookfield last stated its owners' equity in 2017."""
    ends = [d for d in sorted(set(equity) & set(cash)) if not year_end or d >= year_end]
    if not ends:
        return None
    e = ends[-1]
    owed = [d for d in debt if d <= e and _days(d, e) <= 370]
    short, both = instants(facts, SHORT_INVESTMENTS, unit), instants(facts, CASH_AND_INVESTMENTS, unit)
    held = short.get(e) if e in short else max(0.0, both[e] - cash[e]) if e in both else None
    out = {"at": _label(e), "debt": _mn(debt[max(owed)]) if owed else None, "cash": _mn(cash[e]), "short_term_investments": _mn(held), "equity": _mn(equity[e])}
    # Release 236: and its long-term investments (Apple's), which aren't counted as cash: the calculators name them and leave the choice
    other = instants(facts, LONG_INVESTMENTS, unit).get(e)
    return {**out, **({"debt_at": _label(max(owed))} if owed and max(owed) != e else {}), **({"other_investments": _mn(other)} if other and other > 0 else {})}


def _ttm(quarter: dict[str, float], end: str | None = None) -> float | None:
    """The last four quarters added up. `end`: the quarter they must run to; a line last given years ago has no last twelve months (Release 236:
    Marriott's column set four quarters of an old year's EBITDA over today's sales, a margin of 3.2% beside the year's 17.6%)."""
    q = sorted(quarter)[-4:]
    if len(q) < 4 or _days(q[0], q[-1]) > 300 or end is not None and abs(_days(q[-1], end)) > 10:
        return None
    return sum(quarter[x] for x in q)


# a report that tags any of these has a revenue line (cost of sales too: there are no costs of sales without sales)
ALL_REVENUE = TOP_LINE + REVENUE_ELSE + BANK_INTEREST + BANK_OTHER + GROSS_PROFIT + COST_OF_SALES

# what kind of company the filings describe, where the usual business measures don't fit: real estate investment trusts
# (SEC industry code 6798) and business development companies (BDCs: listed lenders to private companies, regulated as
# investment companies, which file N-2 prospectuses beside their 10-Ks and list their holdings at fair value)
BDC_FORMS = {"N-2", "N-2/A", "N-2ASR", "N-2MEF", "N-2 POSASR", "POS 8C", "497", "N-54A", "N-54C", "N-6F", "N-23C3A",
             "N-23C-2"}
KIND_PATHS = {"bdc": ["Finance", "Business Development Company"], "reit": ["Finance", "Real Estate Investment Trusts"]}
OPERATING_INCOME = "Operating Income"        # rel225: the row of the filed operating income (after depreciation); "Operating Profit" is before it (EBITDA)
NO_MARGIN = {"reit": "Operating margin isn't shown for a real estate investment trust: depreciation of its property and "
                     "gains on property sales swing its operating profit, so the margin doesn't measure the business.",
             "bdc": "Operating margin isn't shown for a business development company: its income is interest and "
                    "gains on its loans and investments, so a margin on it doesn't measure the business."}
# a REIT that owns no property, only mortgage loans and securities (a mortgage REIT)
MORTGAGE_REIT = ("Operating margin isn't shown for a mortgage real estate investment trust: it earns interest on "
                 "mortgage loans and securities, and gains and losses on their value swing its operating profit, so the "
                 "margin doesn't measure the business.")


def _forms(subs: dict | None) -> set[str]:
    return set((((subs or {}).get("filings") or {}).get("recent") or {}).get("form") or [])


def company_kind(subs: dict | None, facts: dict | None = None) -> str | None:
    """"reit", "bdc" or None (an operating company), from the SEC industry code, the forms filed and the facts."""
    subs = subs or {}
    sic = str(subs.get("sic") or "")
    if sic == "6798":
        return "reit"
    if sic and not sic.startswith("6"):         # ov252: Red Cat, a maker of drones filed under software, had one of these forms in its list, and its
        return None                             # pages and themes read it as a lender (no EBITDA margin, "revenue" for sales)
    forms = _forms(subs)
    holdings = bool(((facts or {}).get("us-gaap") or {}).get("InvestmentOwnedAtFairValue"))
    if forms & {"10-K", "10-Q"} and (forms & BDC_FORMS or (holdings and sic in ("", "6726", "6799"))):
        return "bdc"
    return None


# why the SEC has no results to show for a company, in plain words: a fact about the company, never a fault
FUND_FORMS = {"N-CSR", "N-CSRS", "N-CSR/A", "N-CEN", "NPORT-P", "NPORT-EX", "N-PX", "N-30D", "N-30B-2", "N-Q", "N-1A",
              "485BPOS", "485APOS", "497K", "N-8A", "40-17G"}
REG_A_FORMS = {"1-K", "1-K/A", "1-SA", "1-U", "1-A", "1-A/A", "1-A POS", "253G2", "1-Z"}
REGISTERING = {"S-1", "S-1/A", "F-1", "F-1/A", "10-12B", "10-12G", "10-12B/A", "10-12G/A", "S-4", "F-4", "424B4", "DRS", "S-11"}
DEREGISTERED = {"15-12G", "15-12B", "15-15D", "15F-12G", "15F-12B", "15F-15D"}
BANK_SIC = {"6021", "6022", "6029", "6035", "6036"}
NO_RESULTS = {
    "fund": "A fund: it files fund reports with the SEC (its holdings and net asset value), not company results, so "
            "there are no business numbers to show.",
    "home": "Files its results with its home-country regulator, not the SEC, so they can't be shown here.",
    "bank": "A bank that files its results with its banking regulator, not the SEC, so they can't be shown here.",
    "reg_a": "Reports under the SEC's small-offering rules (Regulation A), whose reports aren't filed as structured "
             "data, so its results can't be shown here.",
    "no_xbrl": "Files its annual report with the SEC, but not as structured data (XBRL), so its results can't be shown here.",
    "quarters": "Only quarterly results filed so far: the first annual report isn't out yet, so its results can't be shown here.",
    "part_year": "Its first annual report covers less than a full year (the months since it began), so its results "
                 "can't be shown here yet.",
    "new": "Registered with the SEC recently: no annual results filed yet, so they can't be shown here.",
    "stopped": "Has deregistered from SEC reporting, so its results can't be shown here.",
    "untagged": "Files annual reports with the SEC, but their income statements aren't in the structured data (XBRL), "
                "so its results can't be shown here.",
    "none": "Doesn't file annual results with the SEC (no 10-K, 20-F or 40-F), so they can't be shown here.",
}
ANOTHERS_YEARS = ("its statements are those of the business it combined with, and no annual report gives that business's years yet; the years filed "
                  "before are another company's.")      # said after "Since its report of 9 Nov 2026 " (other_accounts_since)
FIRST_YEAR = (NO_RESULTS["quarters"], NO_RESULTS["part_year"])        # a company that reports to the SEC, in its first year
UNREAD = "The company's annual reports are filed as data, but no revenue or profit could be read from them."


def foreign_filer(subs: dict) -> bool:
    """A company based or incorporated outside the US, from the SEC's record of it: its business address marked
    foreign, or a state code for a country or a Canadian province (a letter and a digit: A1 Alberta, X0 the UK)."""
    addr = ((subs.get("addresses") or {}).get("business") or {})
    codes = (addr.get("stateOrCountry"), subs.get("stateOfIncorporation"))
    return bool(addr.get("isForeignLocation")) or any(re.fullmatch(r"[A-Z][0-9]", str(c or "")) for c in codes)


def foreign_otc(symbol: str) -> bool:
    """A foreign company's shares traded over the counter: five letters ending in F (ordinary shares) or Y (ADRs)."""
    return bool(re.fullmatch(r"[A-Z]{4}[FY]", str(symbol or "").upper()))


def no_results(subs: dict | None, facts: dict | None = None, symbol: str = "") -> str:
    """Why there are no annual results to show, from what the company files with the SEC: one of NO_RESULTS."""
    subs = subs or {}
    forms = _forms(subs)
    annual = forms & set(ANNUAL)
    if forms & FUND_FORMS or str(subs.get("sic") or "") in ("6722", "6726") and not annual:
        return NO_RESULTS["fund"]
    cur = currency(facts or {}) or "USD"
    if facts:
        statements = NET_INCOME + OPERATING + ALL_REVENUE
        part = [f for ns in ("us-gaap", "ifrs-full") for c in statements for rows in
                (((facts.get(ns) or {}).get(c) or {}).get("units") or {}).values() for f in rows
                if f.get("form") in ANNUAL and f.get("start") and 20 <= _days(f["start"], f["end"]) < 340]
        if part:
            return NO_RESULTS["part_year"]    # the first annual report covers the months since the company began
        if any(f.get("form") in ANNUAL for ns in ("us-gaap", "ifrs-full") for c in (facts.get(ns) or {}).values()
               for rows in (c.get("units") or {}).values() for f in rows):
            # figures filed as data, but none from an income statement (a shell whose annual report tags only notes and
            # the cash flow): the results aren't in the data, which is a fact about the filing (MS1-013); a statement line
            # tagged in a way we can't read is our gap
            income = NET_INCOME + OPERATING + ALL_REVENUE + PRETAX + EPS
            if not any(f.get("form") in ANNUAL for ns in ("us-gaap", "ifrs-full") for c in income
                       for rows in (((facts.get(ns) or {}).get(c) or {}).get("units") or {}).values() for f in rows):
                return NO_RESULTS["untagged"]
            return UNREAD
    if facts and (quarterly(facts, NET_INCOME, cur) or revenue(facts, "quarter", cur)):
        return NO_RESULTS["quarters"]
    if annual:
        return NO_RESULTS["no_xbrl"]
    if forms & REG_A_FORMS:
        return NO_RESULTS["reg_a"]
    if subs.get("foreign") or foreign_otc(symbol) or forms & {"6-K", "F-6", "SUPPL", "12G3-2B"}:
        return NO_RESULTS["home"]
    if str(subs.get("sic") or "") in BANK_SIC:
        return NO_RESULTS["bank"]
    if forms & DEREGISTERED:
        return NO_RESULTS["stopped"]
    if forms & REGISTERING:
        return NO_RESULTS["new"]
    return NO_RESULTS["none"]


PROFIT_TOTAL = ("ProfitLoss",)
MINORITY_PARTS = ("NetIncomeLossAttributableToRedeemableNoncontrollingInterest", "NetIncomeLossAttributableToNonredeemableNoncontrollingInterest",
                  "NoncontrollingInterestInNetIncomeLossOperatingPartnershipsRedeemable", "NoncontrollingInterestInNetIncomeLossOperatingPartnershipsNonredeemable",
                  "NoncontrollingInterestInNetIncomeLossLimitedPartnershipsRedeemable", "NoncontrollingInterestInNetIncomeLossLimitedPartnershipsNonredeemable",
                  "NoncontrollingInterestInNetIncomeLossJointVenturePartnersRedeemable", "NoncontrollingInterestInNetIncomeLossJointVenturePartnersNonredeemable",
                  "NoncontrollingInterestInNetIncomeLossOtherNoncontrollingInterestsRedeemable",
                  "NoncontrollingInterestInNetIncomeLossOtherNoncontrollingInterestsNonredeemable",
                  "NoncontrollingInterestInNetIncomeLossPreferredUnitHoldersRedeemable", "NoncontrollingInterestInNetIncomeLossPreferredUnitHoldersNonredeemable",
                  "SubsidiaryOrEquityMethodInvesteeMinorityInterestInIncomeOfSubsidiary")
PREFERRED_DIVIDENDS = ("PreferredStockDividendsAndOtherAdjustments", "PreferredStockDividendsIncomeStatementImpact", "DividendsPreferredStock")
MINORITY_PROFIT = ("ProfitLossAttributableToNoncontrollingInterests", "NetIncomeLossAttributableToNoncontrollingInterest")


def owners_profit(read) -> dict[str, float]:
    """{period end: the profit attributable to the parent's shareholders}: as filed (NetIncomeLoss, or the IFRS line), else the total
    profit less the minority's share where both are filed, and only then the narrower or wider lines (profit available to common
    shareholders after preferred dividends and accretion, the total profit). Lane dat57: Pomdoctor's 20-F files no NetIncomeLoss, its
    loss of CNY 130.9 m as ProfitLoss with a nil minority share, and CNY 212.6 m available to common shareholders after the accretion of
    its preferred shares; the page showed the latter, a net margin of -53.2% against -32.7%. `read`: concepts -> {end: value}."""
    out = read(NET_INCOME[:2])
    total, minority, common = read(PROFIT_TOTAL), read(MINORITY_PROFIT), read(NET_INCOME[2:3])
    parts = [x for c in MINORITY_PARTS if (x := read((c,)))]
    preferred = [x for c in PREFERRED_DIVIDENDS if (x := read((c,)))] + [{}]
    for end, t in total.items():
        if end in out and out[end] != t:
            continue
        # Release 261: the profit of the common shareholders and the preferred dividends come to the owners' part, which says whose the rest is: nobody's
        # (Truist's quarters of 2026, printed after its preferred dividends beside those of 2025 before them) or the other owners', given in one line
        # or several (Equity LifeStyle files its total as NetIncomeLoss too: $402 m for the $386 m that is its shareholders')
        others = [m[end] for m in (minority, *parts) if m.get(end)]
        owners = [common[end] + p.get(end, 0.0) for p in preferred] if end in common else []
        near = max(0.001 * abs(t), _rounding(1.5, t, *owners))
        tied = next((t - sum(m) for n in range(1 if others else 0, len(others) + 1) for m in combinations(others, n) if any(abs(t - sum(m) - o) <= near for o in owners)), None)
        if tied is not None:
            out[end] = tied
        elif end not in out and end in minority:
            out[end] = t - minority[end]
        elif end not in out and others and not owners:
            out[end] = t - sum(others)
        elif end not in out and owners and not others and min(abs(t - o) for o in owners) <= 0.01 * abs(t):
            out[end] = t                    # no other owners given, and what is left is a preferred share's part in the profit (CME's quarters)
    for end, v in read(NET_INCOME[2:]).items():
        out.setdefault(end, v)
    return out


def whole_firms(facts: dict, unit: str, read, ni: dict[str, float], kind: str = "quarter") -> list[str]:
    """The quarters whose only filed profit is the whole firm's, in a year whose shareholders had another part of it (Andersen Group's 2025: a loss of
    $130 m, $2.3 m of it its shareholders'; its quarters before the listing give the firm's alone), and the periods given again since only in that total (_owners_rows): not the owners' profit
    for sure, so in doubt."""
    alone = (_lines.of[1] if getattr(_lines, "of", None) and _lines.of[0] is facts else {}).get(("a total alone", unit), {})
    corrected = [e for e, v in ni.items() if e in alone and alone[e] == v]
    if kind != "quarter":
        return corrected
    total, said, others = read(PROFIT_TOTAL), read(NET_INCOME[:3]), read(MINORITY_PROFIT)
    own_y, total_y = flows(facts, NET_INCOME[:2], "annual", unit), flows(facts, PROFIT_TOTAL, "annual", unit)
    apart = [y for y, v in own_y.items() if y in total_y and abs(v - total_y[y]) > CLEARLY * max(abs(v), abs(total_y[y]))]
    return corrected + [e for e, v in ni.items() if e not in corrected and total.get(e) == v and e not in said and e not in others and any(0 <= _days(e, y) < 350 for y in apart)]


def owner_sign(owners: dict, total: dict, minority: dict, pretax: dict | None = None, per_share: dict | None = None, operating: dict | None = None,
               ever: set | frozenset = frozenset(), lost=None) -> set[str]:
    """The shareholders' profit filed with the wrong sign, put right in place (R7V-003: Santander Chile's reports for
    2019 to 2021 tag the profit attributable to its shareholders as -842,467 for a year whose total profit was +852,428,
    so the page showed a bank losing money in a year it made one). A period whose shareholders' profit has the opposite
    sign to the total profit is a sign error when the minority's share says so (total less minority is the same size
    with the other sign) or, without the minority's figure, when the two are of about the same size; a real gap between
    them (a large minority profit beside a shareholders' loss) stands.
    Release 263: a minus is left out far more often than one is added, so which of the two slipped is asked of the statement's other lines. A loss stands unless the profit
    before tax or a share is a profit (Ocular Therapeutix's loss of 2017, $63.4 m, printed as a profit: its total is filed without the minus; CEL-SCI's, Microbot's,
    NioCorp's); a profit stands where a share earned one and the operations or the profit before tax did in some report (`ever`: those periods). Where nothing else is filed
    to ask, there is no figure. A line of the same size as the total, with its sign, may lack the minus as the total does, and says nothing.
    Release 265: a shareholders' loss beside a total profit, no minority filed, is turned into a profit only where the two are one number (within SAME_NUMBER) and another
    line says the year made one. Where they are two numbers the gap may be the other owners' (Brady's quarter to Jan 2012: a loss of $90 m after a write-down, beside 67.7),
    so a profit before tax says nothing of the shareholders' part: neither figure is sure and there is none, unless the loss a share, the operations or `lost` (the
    shareholders' other lines: lost_by) says the loss. The ends left without a figure for this reason are returned."""
    unsure: set[str] = set()
    for end, v in list(owners.items()):
        t = total.get(end)
        if not v or not t or (v > 0) == (t > 0):
            continue
        if end in minority and abs(t - minority[end] - v) <= 0.02 * max(abs(t), abs(v)):          # the other owners' part is the gap between them
            continue
        # ...unless the profit before tax has the shareholders' sign and the total's is the one filed the wrong way round (lane dat57:
        # Aeluma's 10-K tags its net loss of $9.2 m as NetIncomeLoss -9.2 m, profit before tax -9.2 m, and ProfitLoss +9.2 m; the page
        # turned the loss into a 205% net margin)
        p, each, op = ((d or {}).get(end) or 0 for d in (pretax, per_share, operating))
        if p and (p > 0) == (v > 0) and 0.5 <= abs(v) / abs(p) <= 2:
            continue
        if end in minority:
            parent = t - minority[end]
            slip = abs(parent + v) <= 0.02 * abs(t) and abs(parent - v) > 0.02 * abs(t)
        else:
            parent, slip = -v, 0.5 <= abs(v) / abs(t) <= 1.5
        if not slip:
            continue
        says = lambda x: bool(x) and not abs(abs(x) - abs(t)) <= 0.03 * abs(t)          # noqa: E731
        if v < 0:
            if each < 0:
                continue
            one = end in minority or abs(abs(v) / abs(t) - 1) <= SAME_NUMBER
            made = p > 0 and says(p) or each > 0
            if not (one and made):
                nothing = not p and not op and end not in minority
                if (made or nothing or op > 0 and says(op) and not p) and not (lost and lost(end, v)):
                    del owners[end]
                    unsure.add(end)
                continue
        elif each > 0:
            if end in ever or end not in minority and not 0.9 <= v / abs(t) <= 1.1:
                continue
            if not op and not p:
                del owners[end]
                unsure.add(end)
                continue
        elif not each and op > 0 and says(op) and p >= 0:
            continue
        owners[end] = parent
    return unsure


SAME_NUMBER = 0.02              # the shareholders' part and the total within this share of each other are one number, filed with two signs
OWN_LINES = ("ComprehensiveIncomeNetOfTax", "ComprehensiveIncomeAttributableToOwnersOfParent", "NetIncomeLossAvailableToCommonStockholdersBasic",
             "NetIncomeLossAvailableToCommonStockholdersDiluted", "IncomeLossFromContinuingOperations", "ProfitLossFromContinuingOperationsAttributableToOwnersOfParent")
EARNED_SO_FAR = ("RetainedEarningsAccumulatedDeficit", "DevelopmentStageEnterpriseDeficitAccumulatedDuringDevelopmentStage", "RetainedEarnings")


def lost_by(facts: dict, unit: str, read, days: tuple[int, int]):
    """Release 265: whether the shareholders' other lines say a period lost about this much, as a question for owner_sign: a line of their own part below nil and of its
    size (a line can lack its minus, none has one too many), or what the company has earned so far down by it over the period (Loop Industries' quarters of 2021 and
    2022). `days`: how long such a period is. Read only when asked: few filers need it."""
    held: dict = {}

    def said(end: str, v: float) -> bool:
        if not held:
            held["lines"], held["so far"] = [read((c,)) for c in OWN_LINES], [instants(facts, (c,), unit) for c in EARNED_SO_FAR]
        if any(x.get(end, 0) < 0 and 0.5 <= x[end] / v <= 2 for x in held["lines"]):
            return True
        for x in held["so far"]:
            now = next((w for e, w in x.items() if abs(_days(e, end)) <= 5), None)
            if now is not None and any(days[0] <= _days(e, end) <= days[1] and abs(now - w - v) <= 0.05 * abs(v) for e, w in x.items()):
                return True
        return False
    return said


def loss_per_share(facts: dict, unit: str, years: dict[str, float]) -> dict[str, float]:
    """A year's loss a share as the newest report gives it, where that is one figure, basic and diluted (a loss is the same a share either way), and only
    an older report has one named diluted (Elite Health's 2023: -$0.09, the older's -$0.17). Changes `years` in place and returns it."""
    of = {c: {} for c in EPS[:2]}
    for c in of:
        for f in facts_rows(facts, c, unit):
            of[c][f["end"]] = max(of[c].get(f["end"], ""), f.get("filed") or "")
    later = [e for e, day in of[EPS[1]].items() if (years.get(e) or 0) < 0 and "" < of[EPS[0]].get(e, "") < day]
    if later:
        basic = flows(facts, EPS[1:2], "annual", unit)
        years.update({e: basic[e] for e in later if basic.get(e, 0) < 0})
    return years


EPS_ROUNDED = 0.025             # five figures each rounded to a cent


def eps_ttm(facts: dict, cur: str, year_end: str, year: dict, to: str | None = None) -> dict | None:
    """Earnings per share over the last four reported quarters (diluted where given, in the reporting currency per
    ordinary share): {"value", "basis": "ttm", "end"}; else the latest year's (`year`: {year end: EPS}), with "basis":
    "year"; None without either. The four quarters must run back to back and reach the latest year end or past it. `to`: the day the profit of the last
    twelve months runs to: four quarters that stop at the year before it are the year's (Cardlytics gives no total a share since)."""
    unit = f"{cur}/shares"
    # Release 261: the four are the year's less its first months' plus this year's same months', as the profit beside it is, or they mix two statings:
    # then that figure, and the latest year's where the filings leave it in doubt
    now, given = trailing(facts, EPS, unit), trailing(facts, EPS, unit, True)
    newest = max(given, default="")
    q = quarterly(facts, EPS, unit)
    last = sorted(e for e in q if q[e] is not None)[-4:]
    if len(last) == 4 and last[-1] >= year_end and _days(last[0], last[-1]) <= 300 \
            and all(80 <= _days(a, b) <= LONG_QUARTER for a, b in zip(last, last[1:])):
        if last[-1] == year_end and year.get(year_end) is not None:          # four quarters that are the year: its own figure, as the table beside it
            return {"value": year[year_end], "basis": "year" if to and to > year_end else "ttm", "end": year_end}
        four = round(sum(q[e] for e in last), 4)
        if newest <= year_end or newest in now and abs(now[newest] - four) <= max(EPS_ROUNDED, ADDS_UP * abs(four)):
            return {"value": four, "basis": "ttm", "end": last[-1]}
    if newest > year_end and newest in now:
        return {"value": round(now[newest], 4), "basis": "ttm", "end": newest}
    if year.get(year_end) is not None:
        return {"value": year[year_end], "basis": "year", "end": year_end}
    return None


SHELL = 3             # net profits this many times each other, over two years that share most of their months, are two companies'


def _another_companys_years(facts: dict, unit: str, flows_: list[dict]) -> None:
    """A year given twice, a few days apart, with two net profits: the newer report's is the company's, the other its predecessor's (Johnson Controls' year to
    Sep 2015, $1,563 m; the $551 m of 25 Sep is Tyco's, whose registration it took over): nothing of the older one stays."""
    ni = flows_[1]
    filed: dict[str, str] = {}
    for c in NET_INCOME[:2]:
        for e, day in _newest_filed(facts, c, unit).items():
            filed[e] = max(filed.get(e, ""), day)
    ends = sorted(ni)
    for a, b in zip(ends, ends[1:]):
        if 0 < _days(a, b) <= 10 and not _alike(ni.get(a, 0.0), ni.get(b, 0.0), 2.5) and a in filed and b in filed and filed[a] != filed[b]:
            old = min(a, b, key=filed.get)
            for d in flows_:
                d.pop(old, None)
    # Release 265: a year without sales that shares months with one a later report gives, with another net profit altogether, is that of the shell a company went public by
    # (Citius Oncology's year to Sep 2023, a loss of 12.7, went for its shell's to Dec 2023, a profit of 2.4): it goes, with the shell's years before it on the same calendar
    rev, filed = flows_[0], _filed_for(facts, unit, 340, 380)
    day = lambda e: date.fromisoformat(e).timetuple().tm_yday          # noqa: E731
    for e in sorted(ni):
        k = next((k for k in ni if e in ni and 25 < abs(_days(e, k)) <= 185 and not rev.get(e) and "" < filed.get(e, "") < filed.get(k, "") and ni[e] and ni[k]
                  and (ni[e] * ni[k] < 0 or max(ni[e] / ni[k], ni[k] / ni[e]) > SHELL)), None)
        for x in [x for x in ni if x <= e and not rev.get(x) and filed.get(x, "") <= filed[e] and min(a := abs(day(x) - day(e)), 365 - a) <= 10] if k else ():
            for d in flows_:
                d.pop(x, None)


def _merge_year_ends(rev: dict, others: list[dict], balances: list[dict] = ()) -> None:
    """One column per fiscal year. A year's end can be filed a few days apart by different concepts or reports (a
    52/53-week year: 29 and 30 Nov, 24 and 31 Dec), and a note can give figures for other 12 months than the fiscal
    year's (a tax year, an insurance subsidiary's year). Two 12-month period ends under 300 days apart overlap, so
    they are one year: the end with more of the statements behind it (revenue, profit, cash flow...) stands, and
    of two equally covered ends within 10 days of each other the later one. The other is dropped, its values moving
    over only when they are within 10 days and the standing end has none of its own. Equally covered ends further apart
    stay apart. The dicts are changed in place; `balances` (balance-sheet days, quarter ends among them) only gain a
    value on the year's own end."""
    flows_ = [rev, *others]
    score = lambda e: sum(e in d for d in flows_)   # noqa: E731
    ends = sorted(set().union(*flows_))
    groups: list[list[str]] = []
    for e in ends:
        if groups and _days(groups[-1][-1], e) < 300:
            groups[-1].append(e)
        else:
            groups.append([e])
    for g in groups:
        for e in g:
            better = [k for k in g if k != e and abs(_days(e, k)) < 300
                      and (score(k) > score(e) or score(k) == score(e) and k > e and _days(e, k) <= 10)]
            if not better:
                continue
            canon = min(better, key=lambda k: (-score(k), abs(_days(e, k))))
            for d in flows_:
                if e in d:
                    v = d.pop(e)
                    if canon not in d and abs(_days(e, canon)) <= 10:
                        d[canon] = v
            for d in balances:
                if e in d and canon not in d and abs(_days(e, canon)) <= 10:
                    d[canon] = d[e]


def _filed_for(facts: dict, unit: str, shortest: int, longest: int) -> dict[str, str]:
    """{period end: the day of the newest report that gives sales or profit for a period of this many days ending then}."""
    out: dict[str, str] = {}
    for c in TOP_LINE + NET_INCOME + PROFIT_TOTAL:
        for f in _facts(facts, c, unit):
            if f.get("start") and f.get("val") is not None and (f.get("filed") or "") > out.get(f["end"], "") and shortest <= _days(f["start"], f["end"]) <= longest:
                out[f["end"]] = f["filed"]
    return out


def _one_calendar(ends: list[str], filed: dict[str, str], apart: int, by_report: bool = False) -> dict[str, str]:
    """{period end left out: the one that stands}: two periods of one length less than `apart` days from each other share months, and only one of them can be in a table
    whose columns follow each other. The one on the newest's calendar stands, then the newer report's (a company that moved its year end states the year before it again on the new one); `by_report`: the newer report's, whatever
    its calendar."""
    kept: list[str] = []
    out: dict[str, str] = {}
    month = lambda e: date.fromisoformat(fiscal_month_end(e)).month          # noqa: E731
    now = month(max(ends)) if ends else 0
    every = 12 if apart > 200 else 3
    for e in sorted(ends, key=lambda e: (by_report or (month(e) - now) % every == 0, filed.get(e, ""), e), reverse=True):
        near = min((k for k in kept if abs(_days(e, k)) < apart), key=lambda k: abs(_days(e, k)), default=None)
        if near is None:
            kept.append(e)
        else:
            out[e] = near
    return out


YEARS_SHARE, QUARTERS_SHARE = 330, 75          # two years, two quarters, ending closer than this many days share months
ANOTHER = 1.5                                 # sales this many times each other for two years that share most of their months: two companies' (a reverse purchase)


def one_calendar(facts: dict, unit: str, rev: dict, others: list[dict]) -> str:
    """Release 263: a year that shares months with one a newer report gives is left out, in place (Republic Airways' years to Sep 2024, 476, and Dec 2024, 1,474, side by side;
    fuboTV's to Dec and Sep). Where the two are far apart they are two companies', the newer one having bought the listed one and taken over its reports: every year before
    is the other company's too. The day of the company's own first report is given back then, else ""."""
    flows_ = [rev, *others]
    filed = _filed_for(facts, unit, 340, 380)
    ends = sorted(set(rev) | set(others[0]))

    def another(e: str, k: str) -> bool:
        a, b = rev.get(e), rev.get(k)
        return bool(a and b and a > 0 and b > 0 and max(a / b, b / a) > ANOTHER and abs(_days(e, k)) <= 185 and filed.get(k, "") > filed.get(e, ""))
    # (two companies' years: the newer report's are the company's own, also on a calendar it left since: Keurig Green Mountain's to Sep 2017, beside Dr Pepper's to Dec)
    gone = _one_calendar(ends, filed, YEARS_SHARE, by_report=True)
    if not any(another(e, k) for e, k in gone.items()):
        gone = _one_calendar(ends, filed, YEARS_SHARE)
    first = own_since = ""
    for e, k in gone.items():
        if another(e, k):
            day = filed[e]
            first = min(x for x in ends if x not in gone and filed.get(x, "") > day)
            own_since = min(f["filed"] for c in TOP_LINE + NET_INCOME for f in _facts(facts, c, unit)
                            if f["end"] == k and f.get("start") and f.get("filed") and 340 <= _days(f["start"], k) <= 380)
    for e in ends:
        if e in gone or first and e < first:
            for d in flows_:
                d.pop(e, None)
    return own_since


ANOTHER_BASIS = (1.1, 0.05, 0.3)              # a year's sales this many times each other; its net profit apart by this share of sales and of itself


def _given_by_report(facts: dict, unit: str, concepts: tuple) -> dict[tuple, dict[str, dict[str, float]]]:
    """{(day filed, its number): {year end: {concept: value}}} of every annual report."""
    out: dict = {}
    for c in concepts:
        for f in _facts(facts, c, unit):
            if f.get("start") and f.get("val") is not None and f.get("form") in ANNUAL and 340 <= _days(f["start"], f["end"]) <= 380:
                out.setdefault((f.get("filed") or "", f.get("accn") or ""), {}).setdefault(f["end"], {})[c] = float(f["val"])
    return out


def sales_superseded(facts: dict, unit: str, rev: dict[str, float]) -> set[str]:
    """Release 265: the years whose sales only an older report gives, where a newer one states the year's net profit again, far apart, and sales for other years but none
    for it (CONCORD's 2025: its amended report takes the hospitals out of the accounts, a loss of CNY 1,533 m for 93 m and no sales; the CNY 461 m of the first report
    stood beside that loss). The two are of two sets of accounts, and a margin over them is of none. A year older than every one the newer report gives sales for isn't in its
    income statement: a profit it files there is another year's, misdated (Nutanix' report of 2026 files 1,506.8 under the year to Jul 2023, a loss of 254.6)."""
    top, own = _given_by_report(facts, unit, ALL_REVENUE), _given_by_report(facts, unit, NET_INCOME[:2])
    times, of_sales, of_itself = ANOTHER_BASIS
    out = set()
    for e in rev:
        by = sorted(r for r in own if e in own[r])
        if len(by) < 2 or e in top.get(by[-1], {}) or min(top.get(by[-1]) or [e]) >= e or not any(e in top.get(r, {}) for r in by[:-1]):
            continue
        a, b = next(iter(own[by[-2]][e].values())), next(iter(own[by[-1]][e].values()))
        if abs(a - b) > max(of_sales * abs(rev[e]), of_itself * max(abs(a), abs(b))) and abs(a + b) > 0.01 * abs(a):
            out.add(e)
    return out


def superseded_note(years: list[str]) -> str:
    """What a page says of them."""
    return (f"Sales aren't shown for {', '.join(years)}: the newest report states the year's net profit again and gives no sales for it, and the sales of the report before "
            "are on another basis.") if years else ""


def new_basis(facts: dict, unit: str) -> str | None:
    """Release 263: the first year of the basis the company reports on now, where a newer report gave a year both other sales and another net profit. A business sold
    changes the sales only; both change when the accounts are another company's (Lionsgate Studios' year to Mar 2024: -$94 m of the studio alone, then -$1,103 m of the
    whole group it was part of), when a new rule is taken up (life insurers' of 2023) or a year is corrected. The years before, which no report gives on the new basis,
    can't stand in one row with it (-$0.3 m, then -$1,103 m). None where no year was."""
    top, own = _given_by_report(facts, unit, TOP_LINE[:3] + ("Revenue",)), _given_by_report(facts, unit, NET_INCOME[:2])
    times, of_sales, of_itself = ANOTHER_BASIS
    first = None
    reports = sorted(set(top) & set(own))
    for a, b in zip(reports, reports[1:]):
        def again(e: str) -> bool:
            sales = [(top[a][e][c], top[b][e][c]) for c in set(top[a].get(e, {})) & set(top[b].get(e, {}))]
            profit = [(own[a][e][c], own[b][e][c]) for c in set(own[a].get(e, {})) & set(own[b].get(e, {}))]
            return bool(sales and profit) and all(min(x, y) > 0 and max(x / y, y / x) > times and not _slip(max(x / y, y / x)) for x, y in sales) and all(
                abs(x - y) > of_sales * max(sales[0]) and abs(x - y) > of_itself * max(abs(x), abs(y)) and abs(x + y) > 0.01 * abs(x) for x, y in profit)
        both = [e for e in set(own[a]) & set(own[b]) if e in top[a] and e in top[b]]
        # (every year both reports give, or it is one year's correction)
        if both and again(min(both)) and not any(own[a][e] == own[b][e] and top[a][e] == top[b][e] for e in both):
            first = min(set(top[b]) & set(own[b]), default=first)
    return first


OTHER_ACCOUNTS = (1.5, .3)       # the same months' sales this many times apart, and their net profit by this share of itself


def other_accounts_since(facts: dict, unit: str) -> str | None:
    """Release 263: the day of the newest quarterly report where it gives the year before's months with another company's sales and net profit, and no annual report of that
    company is filed here yet: after a reverse purchase the symbol's statements are the other business's (Katapult's report of Nov 2026: 1,311.9 of sales for the nine months
    it had given as 217.9; Helix' after Hornbeck's: 545.5 for 957.3). A business sold changes the sales and leaves the net profit as it was. None for every other company."""
    def given(concepts: tuple, lo: int, hi: int, forms: tuple) -> dict[str, dict[tuple, list[float]]]:
        out: dict = {}
        for c in concepts:
            for f in _facts(facts, c, unit):
                if f.get("start") and f.get("val") and f.get("form") in forms and lo <= _days(f["start"], f["end"]) <= hi:
                    out.setdefault(f.get("filed") or "", {}).setdefault((f["start"], f["end"]), []).append(float(f["val"]))
        return out
    sales = given(TOP_LINE, 80, 290, ("10-Q", "10-Q/A"))
    new = max(sales, default="")
    years = {d: v for d, v in given(TOP_LINE, 340, 380, ANNUAL).items() if d < new}
    if not years or given(TOP_LINE, 340, 380, ANNUAL).keys() - years.keys():
        return None
    made, year = given(NET_INCOME + PROFIT_TOTAL, 80, 290, ("10-Q", "10-Q/A")), {e: max(v) for (_, e), v in years[max(years)].items()}
    times, of_itself = OTHER_ACCOUNTS
    shared = []
    for span, now in sales[new].items():
        was = max((d for d in sales if d < new and span in sales[d] and span in made.get(d, {})), default=None)
        if was is None or span not in made.get(new, {}):
            continue
        a, b = max(sales[was][span]), max(now)
        whole = next((v for e, v in year.items() if 0 <= _days(span[1], e) <= 290 and _days(span[0], e) <= 380), None)
        if min(a, b) <= 0 or not whole or whole <= 0:
            return None
        part = _days(*span) / 365
        shared.append(max(a / b, b / a) > times and not _slip(max(a / b, b / a)) and abs(math.log(whole * part / b)) > abs(math.log(whole * part / a))          # the annual report is the other one's
                      and all(abs(x - y) > of_itself * max(abs(x), abs(y)) for x in made[was][span] for y in made[new][span]))
    return new if shared and all(shared) else None


def quarters_left_out(facts: dict, unit: str, rev: dict, ni: dict, doubted: set, own_since: str, top: dict, years: list[str]) -> set[str]:
    """The quarters that share months with one a newer report gives (Greif's to Jan and Apr 2025, beside Mar and Jun on its new calendar), and, after a reverse purchase
    (one_calendar), those of the company bought: in no report since the buyer's first, or on another calendar than the year's."""
    every = set(rev) | set(ni) | doubted
    whole = {e for e in every if e in rev and e in ni}
    out = set(_one_calendar(sorted(whole), _filed_for(facts, unit, 80, LONG_QUARTER), QUARTERS_SHARE))
    out |= {e for e in every - whole if any(abs(_days(e, k)) < QUARTERS_SHARE for k in whole - out)}
    if own_since and years:
        filed = {**_filed_for(facts, unit, 80, LONG_QUARTER), **{e: d for e, d in _filed_for(facts, unit, 340, 380).items() if e in years}}
        month = lambda e: date.fromisoformat(fiscal_month_end(e)).month          # noqa: E731
        year = lambda e: next((top[y] for y in years if y in top and y >= e), 0) or next((top[y] for y in reversed(years) if y in top), 0)          # noqa: E731
        # (by the figures too: the buyer's first quarterly reports come before its first annual one)
        apart = lambda e: e not in rev or not year(e) or not 1 / 2 < 4 * rev[e] / year(e) < 2          # noqa: E731
        out |= {e for e in every if filed.get(e, "") < own_since and apart(e) or e not in rev or _days(e, years[0]) > 366 or (month(e) - month(years[-1])) % 3}
    return out


def _slip(r: float) -> bool:
    """Whether a ratio is a thousand, a million or a billion (a unit mistag), to within rounding."""
    return any(abs(r / k - 1) <= 0.002 for k in (1e3, 1e6, 1e9))


_SETTLED = 3                      # the reports that must have filed a concept at one scale before a later change of it is read as the mistake


def _changed_scale(rows: list[dict]) -> set[int] | None:
    """The rows of one concept that are at another scale than the company first filed it at, read in the order the reports were filed; None where too
    few reports say what that scale was, for the count of filings to settle: _SETTLED annual reports, or as many of any kind when no more reports
    than those are at the other scale.

    ov r31. A count of filings can't tell: Solitron Devices filed long-term debt of $3,765,000 in its 10-K and $3,765,000,000 for the same day in its
    next two 10-Qs (a ROCE of 0.0%), and Syndax has filed its depreciation of $43,000 as $43,000,000 since its 2022 report, which made an operating
    profit of $69 million of a loss. A report that gives a period already filed at a thousand (a million...) times its amount changed the scale; one
    that agrees with it on another period did too. Their rows go, but for those that repeat an amount as first filed or are plainly at its scale. A period
    first filed at the wrong scale (PEDEVCO's March 2025 quarter: sales of $8,736) is known by the other periods' scale when a later report gives it again."""
    order: dict = {}
    for i, f in enumerate(rows):
        if f.get("val") and f.get("accn"):
            order.setdefault((f.get("filed") or "", f["accn"]), []).append(i)
    first: dict = {}                               # {period: the amount} of the scale first filed at, and of the other
    other: dict = {}
    bad, annual, before, after = set(), 0, 0, 0
    scale, seen = [], []
    for _, at in sorted(order.items()):
        said = [(i, (rows[i].get("start"), rows[i]["end"]), abs(float(rows[i]["val"]))) for i in at]
        mid = median(scale) if scale else None
        for _, k, v in said:
            if k in first and _slip(max(v / first[k], first[k] / v)) and abs(math.log(v / mid)) < abs(math.log(first[k] / mid)):
                bad.update(i for i, at_k, was in seen if at_k == k and was != v and _slip(max(v / was, was / v)))
                other[k], first[k] = first[k], v
        votes = 0
        for _, k, v in said:
            for known, side in ((first, 1), (other, -1)):
                if k in known:
                    r = v / known[k]
                    votes += side if 0.95 <= r <= 1.05 else -side if _slip(max(r, 1 / r)) else 0
                    break
        seen += said
        for i, k, v in said:
            if k in first:
                wrong = _slip(max(v / first[k], first[k] / v))
            else:                                  # a period of its own: with the report, unless it is nearer to the first scale than to a thousandth of it
                wrong = votes < 0 and mid is not None and abs(math.log10(v / mid)) > 1.5
            if wrong:
                bad.add(i)
                other.setdefault(k, v)
            else:
                first.setdefault(k, v)
                scale.append(v)
        after += any(i in bad for i in at)
        if not bad:
            before += 1
            annual += any(str(rows[i].get("form") or "").startswith(ANNUAL_FORMS) for i in at)
    return bad if annual >= _SETTLED or before >= max(_SETTLED, after) else None


def drop_scale_slips(facts: dict) -> dict:
    """The facts without a figure a later report filed a thousand times too big or too small (MS1-009: Coherent's 2025
    annual report tags its 2023 depreciation 681,687,000,000 where every other filing says 681,687,000, which made an
    operating margin of 13,000%). For one period and concept, filings that give two values a power of 1000 apart: the
    value most filings agree on stands, else the one nearer the scale of the concept's other periods. Per-share and
    share counts are left alone (a reverse split restates them by such a ratio for a reason).

    ov r31: where the company had filed the concept at one scale for years, the reports that changed it are the wrong ones, however many (_changed_scale)."""
    facts = mend_per_share(mend_spans(drop_next_years(facts)))
    wrong = wrong_filings(facts)              # ov252: a whole filing first, or its figures would weigh in what a concept's scale is taken to be
    if wrong:
        facts = _without_filings(facts, wrong)
    out = dict(facts)
    for ns in ("us-gaap", "ifrs-full"):
        changed = {}
        for name, body in (facts.get(ns) or {}).items():
            units = {}
            for unit, rows in (body.get("units") or {}).items():
                if "/" in unit or unit in ("shares", "pure") or len(rows) < 2:
                    continue
                by: dict = {}
                for i, f in enumerate(rows):
                    if f.get("val"):
                        by.setdefault((f.get("start"), f["end"]), []).append((i, abs(float(f["val"]))))
                bad: set[int] = set()
                typical = None
                for group in by.values():
                    vals = sorted(v for _, v in group)
                    if len(group) < 2 or not _slip(vals[-1] / vals[0]) or any(vals[0] * 1.05 < v < vals[-1] / 1.05 for v in vals):
                        continue                      # one value, or not just two scales
                    big = [i for i, v in group if v > vals[0] * 1.05]
                    small = [i for i, v in group if v <= vals[0] * 1.05]
                    if len(big) == len(small):         # a tie: the scale the concept has in its other periods
                        if typical is None:
                            alls = sorted(g[-1][1] for g in (sorted(x, key=lambda y: y[1]) for x in by.values()))
                            typical = alls[len(alls) // 2]
                        if len(by) < 3 or not typical:
                            continue                   # nothing else to judge by
                        keep_small = abs(math.log(vals[0] / typical)) <= abs(math.log(vals[-1] / typical))
                        bad.update(big if keep_small else small)
                    else:
                        bad.update(big if len(small) > len(big) else small)
                if bad:
                    bad = _changed_scale(rows) or bad
                    units[unit] = [f for i, f in enumerate(rows) if i not in bad]
            if units:
                changed[name] = {**body, "units": {**body["units"], **units}}
        if changed:
            out[ns] = {**facts[ns], **changed}
    return out


def drop_next_years(facts: dict) -> dict:
    """Release 263: the facts without a figure a report gave for a year that is the next year's, to the digit, where the reports before it gave the year another
    (Burlington's of Mar 2025 tags the net profit of its year to Jan 2022 as $230.123 m, the next year's; the year's own is $408.839 m). Nor one month's under a quarter's
    dates too (Aimco's January 2026, its last before liquidation)."""
    out = dict(facts)
    slipped: set[tuple[str, str]] = set()              # (report, year's end): of the amounts, for the figures a share (on their own a split restates them)
    for ns, a_share in (("us-gaap", False), ("ifrs-full", False), ("us-gaap", True), ("ifrs-full", True)):
        changed = {}
        for name, body in (out.get(ns) or {}).items():
            units = {}
            for unit, rows in (body.get("units") or {}).items():
                if unit in ("shares", "pure") or ("/" in unit) != a_share or a_share and not slipped:
                    continue
                by: dict[str, dict[str, tuple[int, float]]] = {}
                for i, f in enumerate(rows):
                    if f.get("start") and f.get("val") and f.get("accn") and f.get("form") in ANNUAL and 340 <= _days(f["start"], f["end"]) <= 380:
                        by.setdefault(f["accn"], {})[f["end"]] = (i, float(f["val"]))
                months = {(f.get("accn"), f["end"], f.get("val")) for f in rows if f.get("start") and f.get("val") and _days(f["start"], f["end"]) <= 45}
                bad = {i for i, f in enumerate(rows) if months and f.get("start") and (f.get("accn"), f["end"], f.get("val")) in months and 80 <= _days(f["start"], f["end"]) <= LONG_QUARTER}
                for accn, years in by.items():
                    ends = sorted(years)
                    for a, b in zip(ends, ends[1:]):
                        i, v = years[a]
                        digits = len(f"{abs(v):.10g}".replace(".", "").strip("0"))
                        if v != years[b][1] or not 340 <= _days(a, b) <= 390 or digits < (2 if a_share else 3):
                            continue
                        if sum(x == v for _, x in years.values()) > 2:          # the same every year (GRAIL's amortisation)
                            continue
                        others = [(rows[x[a][0]].get("filed") or "", x[a][1]) for k, x in by.items() if k != accn and a in x]
                        if (any(day < (rows[i].get("filed") or "") for day, _ in others) and all(abs(abs(w) - abs(v)) > (0.05 if digits > 3 else 0.5) * abs(v) for _, w in others)
                                and (not a_share or (accn, a) in slipped)):
                            bad.add(i)
                            slipped.add((accn, a))
                if bad:
                    units[unit] = [f for i, f in enumerate(rows) if i not in bad]
            if units:
                changed[name] = {**body, "units": {**body["units"], **units}}
        if changed:
            out[ns] = {**out[ns], **changed}
    return out


NOT_A_QUARTER = 2.5               # a last quarter this many times each other one near it, that the nine months before don't leave room for, is the year's


def mend_spans(facts: dict) -> dict:
    """Release 263: the facts without a year's figure on a quarter's dates, or a quarter's on a year's. An annual report that gives one amount for the year and for its
    last quarter, after nine months that were not nil, has one of the two on the wrong dates: the one that is out of step with the quarters around. Where it gives a last
    quarter as large as a year and no year at all, it isn't shown as the quarter either; it is the year's only where the same report has another year's known total on a
    quarter's dates too (L3Harris' of Feb 2026: 21,865 for Oct to Dec 2025, beside 21,325, all of 2024, for the last quarter of 2024)."""
    out = dict(facts)
    closes: dict[str, set[str]] = {}              # {report: the ends of the years it gives}: a last quarter ends on one (a loss in the middle of a year is a quarter's own)
    for ns in ("us-gaap", "ifrs-full"):
        for body in (facts.get(ns) or {}).values():
            for rows in (body.get("units") or {}).values():
                for f in rows:
                    if f.get("start") and f.get("form") in ANNUAL and 340 <= _days(f["start"], f["end"]) <= 380:
                        closes.setdefault(f.get("accn") or "", set()).add(f["end"])
    for ns in ("us-gaap", "ifrs-full"):
        changed = {}
        for name, body in (facts.get(ns) or {}).items():
            units = {}
            for unit, rows in (body.get("units") or {}).items():
                if "/" in unit or unit in ("shares", "pure"):
                    continue
                spans = [(_days(f["start"], f["end"]) if f.get("start") and f.get("val") else 0) for f in rows]
                quarters = [i for i, d in enumerate(spans) if 80 <= d <= LONG_QUARTER]
                ours = [i for i in quarters if rows[i].get("form") in ANNUAL and rows[i]["end"] in closes.get(rows[i].get("accn") or "", ())]
                if not ours:
                    continue
                size = {i: abs(float(rows[i]["val"])) for i, d in enumerate(spans) if d}
                years: dict[str, list[int]] = {}
                for i, d in enumerate(spans):
                    if 340 <= d <= 380:
                        years.setdefault(rows[i]["end"], []).append(i)
                top = max(size[i] for i in quarters)
                bad: set[int] = set()
                moved: dict[int, dict] = {}
                on_a_year: dict[str, list[int]] = {}              # {report: its quarters' rows that are as large as a year}
                for i in ours:
                    e, v = rows[i]["end"], size[i]
                    same = [j for j in years.get(e, ()) if abs(float(rows[j]["val"]) - float(rows[i]["val"])) <= 0.001 * v]
                    if years.get(e) and not same or not same and v < top / NOT_A_QUARTER:
                        continue
                    near = [size[j] for j in quarters if 60 <= abs(_days(rows[j]["end"], e)) <= 400 and abs(size[j] - v) > 0.001 * v
                            and not any(abs(size[k] - size[j]) <= 0.001 * size[j] for k in years.get(rows[j]["end"], ()))]          # (nor another year's on a quarter's dates)
                    before = [size[j] for j, d in enumerate(spans) if 250 <= d <= 290 and 75 <= _days(rows[j]["end"], e) <= LONG_QUARTER]
                    nine = max(before, default=sum(size[j] for j in {rows[j]["end"]: j for j in quarters if 60 <= _days(rows[j]["end"], e) <= 290}.values()))
                    if len(near) < 2 or nine <= 0.1 * v:
                        continue
                    if same and name in TOP_LINE and v < 1.6 * max(near) and nine > v:          # the year's is the quarter's
                        bad.update(same)
                    elif same or v > NOT_A_QUARTER * max(near) and 0.6 < v / (nine * 4 / 3) < 1.6 and v > nine:
                        bad.add(i)
                        on_a_year.setdefault(rows[i].get("accn") or "", []).append(i)
                for accn, group in on_a_year.items():
                    if any(years.get(rows[i]["end"]) for i in group):
                        for i in group:
                            if not years.get(rows[i]["end"]):
                                moved[i] = {**rows[i], "start": (date.fromisoformat(rows[i]["end"]) - timedelta(days=364)).isoformat()}
                if name not in TOP_LINE:             # (a profit can be a whole year's in one quarter: only what the report itself shows)
                    bad = {i for i in bad if i in moved or years.get(rows[i]["end"])}
                if bad:
                    units[unit] = [moved.get(i, f) for i, f in enumerate(rows) if i not in bad or i in moved]
            if units:
                changed[name] = {**body, "units": {**body["units"], **units}}
        if changed:
            out[ns] = {**facts[ns], **changed}
    return out


WEIGHTED = ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
            "AdjustedWeightedAverageShares", "WeightedAverageShares")
OWN_PROFIT = ("NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss")
TO_COMMON = ("NetIncomeLossAvailableToCommonStockholdersBasic", "NetIncomeLossAvailableToCommonStockholdersDiluted", "ProfitLossAttributableToOrdinaryEquityHoldersOfParentEntity")
ONE_FIGURE = 0.015                # a profit over its shares and the figure a share beside it: one figure, within this share of it or its last digit


def mend_per_share(facts: dict) -> dict:
    """Release 263: a report's net profit, the shares it was divided by and the figure a share are one sum, so a slip in one of them shows in the other two (the same report,
    the same period). A loss a share filed without its minus is a loss (Ivanhoe Electric: 1.95 a share beside a loss of $199 m; Purple, TMC); a net loss filed without its
    minus is one too, where the report's own loss before tax or from operations says so (Ur-Energy 2021: $22.9 m beside -$0.12 a share); a figure a share in cents is given
    in the whole unit (Ultralife: 38 for $0.38); and one that is neither, on the other side of nil, goes."""
    # {(report, start, end): {concept: value}}
    def read(names: tuple, unit_of) -> dict[tuple, dict[str, float]]:
        out: dict = {}
        for ns in ("us-gaap", "ifrs-full"):
            for c in names:
                for unit, rows in (((facts.get(ns) or {}).get(c) or {}).get("units") or {}).items():
                    if unit_of(unit):
                        for f in rows:
                            if f.get("start") and f.get("val") is not None and f.get("accn"):
                                out.setdefault((f["accn"], f["start"], f["end"]), {}).setdefault(c, float(f["val"]))
        return out
    money = lambda u: "/" not in u and u not in ("shares", "pure")          # noqa: E731
    each = read(EPS, lambda u: u.endswith("/shares"))
    shares, own = read(WEIGHTED, lambda u: u == "shares"), read(OWN_PROFIT, money)
    common, above, minority = read(TO_COMMON, money), read(PRETAX + OPERATING, money), read(MINORITY_PROFIT, money)
    LOSS, PROFIT = "loss", "profit"
    mend: dict[tuple, dict[str, float | None]] = {}              # {(report, start, end): {concept: 0.01, LOSS: the amount with its minus, PROFIT: without, None: left out}}
    for k, es in each.items():
        ns, ws = own.get(k) or {}, [w for w in (shares.get(k) or {}).values() if w > 0]
        profit = next((ns[c] for c in OWN_PROFIT if ns.get(c)), None)
        if not ws or not profit:
            continue
        usual = statistics.median([w for (_, _, d), x in shares.items() for w in x.values() if w > 0 and abs(_days(d, k[2])) <= 800]) if any(abs(e) >= 1 for e in es.values()) else None
        for c, e in es.items():
            if not e:
                continue
            if abs(e) > 1e5 and abs(e) * 100 > min(ws):          # a count of shares under the name of a figure a share (Nu's 1,602,126)
                mend.setdefault(k, {})[c] = None
                continue
            near = min((profit / w for w in ws), key=lambda q: abs(math.log(abs(q / e))))
            step = 10.0 ** -max(0, len(f"{abs(e):.10f}".rstrip("0").split(".")[1]))
            one = lambda a, b, digit: abs(abs(a) - abs(b)) <= max(ONE_FIGURE * abs(b), 0.51 * digit)          # noqa: E731
            if profit * e > 0:
                # ...the whole profit without its minus, beside the owners' part and the loss a share that have theirs
                part = (minority.get(k) or {}).values()
                for n, v in ns.items() if profit < 0 else ():
                    if v > 0 and (any(_alike(-v, profit + m, 2.5) for m in part) or not part and 0.9 < v / -profit < 1.1):
                        mend.setdefault(k, {})[n] = LOSS
                # (the shares as the years around have them: Waters' of Jun 2025 is a hundred times its own)
                if abs(e) >= 1 and one(e / 100, near, step / 100) and abs(e / near) > 50 and usual and usual / 3 < profit / near < usual * 3:
                    mend.setdefault(k, {})[c] = 0.01
                continue
            if any(v * e > 0 for v in (common.get(k) or {}).values()):          # preferred dividends turned it
                continue
            if one(e, near, step):
                said = [v for v in (above.get(k) or {}).values() if v and not _alike(v, profit)]
                if profit < 0 and any(v > 0 and abs(v / profit) > 0.9 for v in ns.values()):          # the whole profit is one and the owners' a loss: which, the lines above say
                    if said and all(v > 0 for v in (above.get(k) or {}).values() if v):
                        mend.setdefault(k, {}).update({n: PROFIT for n, v in ns.items() if v < 0})
                    elif said and all(v < 0 for v in said):
                        mend.setdefault(k, {}).update({c: LOSS, **{n: LOSS for n, v in ns.items() if v > 0 and abs(v / profit) > 0.9}})
                elif profit < 0 and any(v >= -profit for v in (above.get(k) or {}).values()):
                    continue                       # (a profit before tax larger than the loss: nothing says which of the two slipped)
                elif profit < 0:
                    mend.setdefault(k, {})[c] = LOSS
                elif said and all(v < 0 for v in said) and all(v < 0 for v in es.values() if v):
                    mend.setdefault(k, {}).update({n: LOSS for n, v in {**ns, **(above.get(k) or {})}.items() if v > 0 and _alike(v, profit)})
            elif abs(e / near) > 1000 and abs(e) > 1:
                mend.setdefault(k, {})[c] = None
    if not mend:
        return facts
    names = {c for m in mend.values() for c in m}
    out = dict(facts)
    for ns in ("us-gaap", "ifrs-full"):
        changed = {}
        for c in names & set(facts.get(ns) or {}):
            body = facts[ns][c]
            units = {}
            for unit, rows in (body.get("units") or {}).items():
                new = []
                for f in rows:
                    by = (mend.get((f.get("accn"), f.get("start"), f["end"])) or {}).get(c, 1)
                    if by is not None:
                        new.append(f if by == 1 or not f.get("val") else {**f, "val": -abs(f["val"]) if by == LOSS else abs(f["val"]) if by == PROFIT else round(f["val"] * by, 6)})
                units[unit] = new
            changed[c] = {**body, "units": units}
        if changed:
            out[ns] = {**facts[ns], **changed}
    return out


WHOLE_FILING = 3                  # the least figures of one filing at another scale than the company's other reports give for the same periods


def wrong_filings(facts: dict) -> set[str]:
    """The filings whose unit is wrong: at least WHOLE_FILING of their amounts a power of 1000 from what another report gives for the same concept and
    period, more of them so than agree with another report, and further out than every report they differ from (two reports that differ and nothing to
    tell them apart by: neither)."""
    slips: dict = {}
    agree: dict = {}
    against: dict = {}
    groups = []
    for ns in ("us-gaap", "ifrs-full"):
        for body in (facts.get(ns) or {}).values():
            for unit, rows in (body.get("units") or {}).items():
                if "/" in unit or unit in ("shares", "pure") or len(rows) < 2:
                    continue
                by: dict = {}
                for f in rows:
                    if f.get("val") and f.get("accn"):
                        by.setdefault((f.get("start"), f["end"]), {})[f["accn"]] = abs(float(f["val"]))
                for g in by.values():
                    if len(g) < 2:
                        continue
                    groups.append(g)
                    lo, hi = min(g.values()), max(g.values())
                    if hi / lo < 900 or not _slip(hi / lo):
                        continue
                    small = [a for a, v in g.items() if v <= lo * 1.05]
                    big = [a for a, v in g.items() if v >= hi / 1.05]
                    for a in small + big:
                        slips[a] = slips.get(a, 0) + 1
                        against.setdefault(a, set()).update(big if a in small else small)
    if not any(n >= WHOLE_FILING for n in slips.values()):
        return set()
    for g in groups:
        vals = sorted(g.values())
        for a in g:
            if a in slips and sum(1 for v in vals if g[a] / 1.05 <= v <= g[a] * 1.05) > 1:
                agree[a] = agree.get(a, 0) + 1
    out_by = {a: n - agree.get(a, 0) for a, n in slips.items()}
    return {a for a, n in slips.items() if n >= WHOLE_FILING and out_by[a] > 0 and all(out_by[b] < out_by[a] for b in against[a])}


def _without_filings(facts: dict, wrong: set) -> dict:
    """The facts without every amount of the filings whose unit is wrong (ov252: Universe Pharmaceuticals' report for the year to Sep 2025, a thousand
    times too large: its new year has no other report to be compared with, and is as wrong as its earlier years). Counts of shares stay."""
    out = dict(facts)
    for ns in ("us-gaap", "ifrs-full"):
        if facts.get(ns):
            out[ns] = {name: {**b, "units": {u: rows if u in ("shares", "pure") else [f for f in rows if f.get("accn") not in wrong]
                                             for u, rows in (b.get("units") or {}).items()}} for name, b in facts[ns].items()}
    return out


def left_out_years(before: dict, after: dict) -> list[str]:
    """The year ends an annual report gave results for that are gone since the filings at the wrong scale were left out, as a table's columns name them."""
    def ends(facts: dict) -> set[str]:
        return {f["end"] for ns in ("us-gaap", "ifrs-full") for n in NET_INCOME for rows in (((facts.get(ns) or {}).get(n) or {}).get("units") or {}).values()
                for f in rows if f.get("start") and _days(f["start"], f["end"]) >= 350}
    return [_label(e) for e in sorted(ends(before) - ends(after))]


class _Results(NamedTuple):
    two: set                     # the periods whose sales are left out by two_totals
    either: set                  # the periods whose net profit is left out by owner_sign: a loss or a profit, the filings don't say which
    rows: tuple                  # sales, net profit, operating profit, the same as filed only, depreciation, EBITDA: each {period end: value}
    errors: list


def _results(facts: dict, subs: dict, cur: str, lender: bool, kind: str) -> _Results:
    """The lines of the results for one kind of period (reader)."""
    read = reader(facts, kind, cur)
    two: set[str] = set()
    rev, ni = revenue(facts, kind, cur, two), owners_profit(read)
    pretax, tax = before_tax(facts, kind, cur), read(TAX)
    # (a report's other line for the parent's part speaks as its profit before tax does: Right on Brands' losses, its total filed without the minus sign)
    either = owner_sign(ni, read(PROFIT_TOTAL), read(MINORITY_PROFIT), {**read(("IncomeLossAttributableToParent",)), **pretax},
               reader(facts, kind, f"{cur}/shares")(EPS) if kind in ("annual", "quarter") else None, read(OPERATING),
               {f["end"] for c in PRETAX + OPERATING for f in _facts(facts, c, cur) if (f.get("val") or 0) > 0 and f.get("start") and
                (340 <= _days(f["start"], f["end"]) <= 380 if kind == "annual" else 80 <= _days(f["start"], f["end"]) <= LONG_QUARTER)},
               lost_by(facts, cur, read, (80, LONG_QUARTER) if kind.startswith("quarter") else (340, 380)))
    if AS_GIVEN not in kind:
        for e in whole_firms(facts, cur, read, ni, kind):
            del ni[e]
    # a loss-making company whose income statement stops at the loss before tax (nothing to tax): that is its profit
    # (MS1-013: Micromem's 20-F tags ProfitLossBeforeTax and no ProfitLoss)
    for e, v in pretax.items():
        if e not in ni and e not in either and (tax.get(e) == 0 or tax.get(e) is None and v < 0):
            ni[e] = v
    errors = reconcile_financial(facts, subs, cur, rev, ni, kind)
    op = read(OPERATING)
    # rel225 (MSFT FY26 "Operating Profit 189,537 / OPM 57.1%", its EBITDA, beside a filed operating income of 155,237, 46.8%): the operating income
    # as filed, after depreciation, is a line of its own; a year with none filed has none (the profit worked out below is for the EBITDA only)
    filed_op = dict(op)
    # many companies show no operating profit line (Alcoa, HCA): then profit before tax with the interest it paid added
    # back (EBIT, as EBITDA is usually defined), else revenue less total costs
    interest, costs = ({}, {}) if lender else (interest_cost(facts, kind, cur), read(TOTAL_COSTS))
    for e, v in pretax.items() if not lender else ():
        if e not in op and e in interest:
            op[e] = v + interest[e]
    for e, c in costs.items():
        if e not in op and e in rev:
            op[e] = rev[e] - c
    dep = _depreciation(facts, kind, cur)
    # depreciation is part of the costs: more of it than the revenue and operating result put together is a figure filed
    # in the wrong scale (MS1-009: InspireMD's $188 million on $5 million of sales), not a cost to add back
    for e in [e for e, v in dep.items() if e in rev and v > DEP_SLACK * max(abs(rev[e]), abs(op.get(e) or 0))]:
        del dep[e]
    # operating profit as on the Indian pages: before depreciation (EBITDA), so margins and EV/EBITDA mean the same
    return _Results(two, either, (rev, ni, op, filed_op, dep, {e: v + dep[e] if v is not None and dep.get(e) is not None else None for e, v in op.items()}), errors)


def build(facts_json: dict, subs: dict | None = None, years: int = 12, symbol: str = "") -> dict:
    """The company in the deep dive's shape: P&L, balance sheet and cash flow by year, the last twelve quarters,
    and the industry path, in millions of the currency the company reports in (US dollars for nearly all)."""
    raw = facts_json.get("facts") or {}
    facts = drop_scale_slips(raw)
    scale_out = left_out_years(raw, facts)
    subs = subs or {}
    cur = currency(facts) or "USD"
    sic = str(subs.get("sic") or "")
    lender = sic[:2] in ("60", "61") or sic[:3] in ("620", "621", "622", "671")     # interest is a lender's cost of sales
    # Release 261: a year, its quarters and the last twelve months are read by the same rules; the last two once more with the figures the filings
    # leave in doubt, and what comes out otherwise is not shown
    _lines.of = (facts, {})
    try:
        year, quarter, ttm = (_results(facts, subs, cur, lender, k) for k in ("annual", "quarter", "ttm"))
        quarter_given, ttm_given = (_results(facts, subs, cur, lender, k + AS_GIVEN) for k in ("quarter", "ttm"))
        ttm_year = _results(facts, subs, cur, lender, "ttm" + ITS_YEAR)
        alone = _lines.of[1].get(("a total alone", cur), {})
    finally:
        _lines.of = None
    figure_errors = year.errors
    rev_a, ni_a, op_a, filed_op_a, dep_a, eb_a = year.rows
    in_doubt = [quarters_in_doubt(a, q, g) for a, q, g in zip(year.rows, quarter.rows, quarter_given.rows)]
    rev_q, ni_q, op_q, filed_op_q, dep_q, eb_q = ({e: v for e, v in q.items() if e not in out} for q, out in zip(quarter.rows, in_doubt))
    read_a, read_q = reader(facts, "annual", cur), reader(facts, "quarter", cur)
    eps_a = loss_per_share(facts, f"{cur}/shares", flows(facts, EPS, "annual", unit=f"{cur}/shares"))
    cfo_a, cfi_a, _ = us_cash.totals(facts, cur)
    capex_a, div_a = us_cash.capital_spending(facts, cur), us_cash.dividends(facts, cur)
    ppe, debt, equity, cash = instants(facts, PPE, cur), _debt(facts, cur), _equity(facts, cur), instants(facts, CASH, cur)

    _another_companys_years(facts, cur, [rev_a, ni_a, op_a, filed_op_a, eb_a, dep_a, eps_a, cfo_a, cfi_a, capex_a, div_a])
    _merge_year_ends(rev_a, [ni_a, op_a, filed_op_a, eb_a, dep_a, eps_a, cfo_a, cfi_a, capex_a, div_a], [ppe, debt, equity, cash])

    own_since = one_calendar(facts, cur, rev_a, [ni_a, op_a, filed_op_a, eb_a, dep_a, eps_a, cfo_a, cfi_a, capex_a, div_a])
    superseded = sales_superseded(facts, cur, rev_a)
    for e in superseded:
        for d in (rev_a, op_a, eb_a):
            d.pop(e, None)
    basis_from = new_basis(facts, cur)
    before_it = sorted(e for e in set(rev_a) | set(ni_a) if basis_from and e < basis_from and _days(e, basis_from) > 10)
    for d in (rev_a, ni_a, op_a, filed_op_a, eb_a, dep_a, eps_a, cfo_a, cfi_a, capex_a, div_a) if before_it else ():
        for e in [e for e in d if e <= before_it[-1]]:
            del d[e]
    basis_note_years = (f"Not shown: the years before {_label(ends_from)}. A newer report gives {_label(ends_from)} with other sales and another net profit (another company's accounts, a new "
                        "accounting rule or a correction), and no report gives the years before on that basis.") if before_it and (
        ends_from := min((e for e in set(rev_a) | set(ni_a)), default=basis_from)) else ""
    other_calendar = {e for e in set(rev_q) | set(ni_q) | in_doubt[0] if before_it and e <= before_it[-1]} | quarters_left_out(facts, cur, rev_q, ni_q, in_doubt[0], own_since, rev_a, sorted(ni_a or rev_a))
    for e in other_calendar:
        for d in (rev_q, ni_q, op_q, filed_op_q, dep_q, eb_q):
            d.pop(e, None)

    op_costs_a = flows(facts, OPERATING_COSTS, "annual", cur)

    def no_revenue_line(e: str) -> bool:      # the year's annual report has no revenue line at all
        if e not in ni_a or e in rev_a:
            return False
        # an operating result of exactly the operating costs: nothing earned in the income statement, though a note may tag
        # a line named like revenue (a milestone, a lease) or a cost of revenue (DATA: JSPR, NCEL, SCNI)
        if no_sales_in_statement(op_a, op_costs_a, e, ni_a):
            return True
        # (an operating profit with no revenue behind it is a revenue we didn't read, not a year without sales)
        if (op_a.get(e) or 0) > 0:
            return False
        if (_not_in_report(facts, NET_INCOME, ALL_REVENUE, e, cur, that_year=True)
                and not _accns_for(facts, NET_INCOME, e, cur) & _revenue_like_accns(facts, e, cur)):
            return True
        # a loss with no operating profit, and no revenue-like figure above nil for the year (a gross profit of nil, a line
        # of nothing, a total since the company began): no sales that year (MS1-011)
        return ni_a[e] < 0 and not _sales_above_nil(facts, e, cur)

    # (a year whose profit or loss the filings leave open keeps its column: owner_sign)
    ends = sorted(set(rev_a) | set(ni_a) | {e for e in year.either if all(abs(_days(e, x)) >= YEARS_SHARE for x in {**rev_a, **ni_a}) and not (before_it and e <= before_it[-1])})
    # the oldest years can come only from a note or another statement that goes back further than the income
    # statement (revenue by segment over three years, profit in the statement of equity): revenue without a profit, or
    # a profit without the revenue the same report gives for other years. Those years are left out.
    while len(ends) > 1 and (ends[0] not in ni_a and any(e in ni_a for e in ends[1:])
                             or ends[0] not in rev_a and not no_revenue_line(ends[0]) and any(e in rev_a for e in ends[1:])):
        ends.pop(0)
    ends = ends[-years:]
    if not ends:
        raise NoNumbers(SEC.name, no_results(subs, facts, symbol))
    if other := other_accounts_since(facts, cur):
        raise NoNumbers(SEC.name, f"Since its report of {date.fromisoformat(other):%-d %b %Y} {ANOTHERS_YEARS}")
    kind = company_kind(subs, facts)
    no_revenue = [_label(e) for e in ends if no_revenue_line(e)]
    # years the structured data has a profit for but no sales line under any standard label, or sales but no profit: the
    # company tags the line with a label of its own (Intrepid Potash's sales, Tanger's profit), so the figure isn't in the
    # SEC's data, not one we failed to read (MS1-011)
    sales_untagged = [_label(e) for e in ends if e in ni_a and e not in rev_a and _label(e) not in no_revenue
                      and not _sales_named(facts, e, cur) and e not in superseded]
    profit_untagged = [_label(e) for e in ends if e in rev_a and e not in ni_a and e not in year.either]
    tagged_capex = bool(capex_a)
    for i, e in enumerate(ends):
        # a year whose cash flow statement shows no purchases of plant and equipment at all, and whose plant is known
        # and didn't grow, or which has no plant and no depreciation at all: capex was nil, not missing. Plant that
        # stopped being tagged (a bank folding it into other assets) or depreciation without plant (an aircraft lessor's
        # fleet) leaves it unknown.
        if e in ppe:
            still = i > 0 and ends[i - 1] in ppe and ppe[e] <= ppe[ends[i - 1]]
        else:
            still = not ppe and not dep_a.get(e)
        # (R211: NextEra tags its capital spending under names of its own in every year, so a year its plant happened not to grow read as nil
        # beside $3.9 bn of depreciation: with depreciation and no capex line read in any year, it is unknown)
        if (e not in capex_a and e in cfo_a and still and (tagged_capex or not dep_a.get(e)) and _not_in_report(facts, CFO, CAPEX, e, cur)
                and us_cash.nothing_spent(facts, e, cfi_a.get(e), dep_a.get(e), ppe.get(e), cur)):
            capex_a[e] = 0.0
        # ...and a balance sheet with no borrowings on it, from a report with no interest expense either: no debt
        if e not in debt and e in equity and _not_in_report(facts, EQUITY + EQUITY_TOTAL, DEBT_ANY + INTEREST, e, cur, instant=True):
            debt[e] = 0.0
    # the last three years' cash flow statements show no purchase of plant and equipment at all (or no cash flow figures
    # at all in the data): there is no capex to show, which is a fact about the filings (MS1-012)
    last3 = ends[-3:]
    capex_untagged = len(last3) == 3 and not any(e in capex_a for e in last3) and (
        not any(e in cfo_a for e in last3) or all(_not_in_report(facts, CFO, CAPEX, e, cur) for e in last3 if e in cfo_a))
    cols = [_label(e) for e in ends]
    no_margin = kind in NO_MARGIN
    left_out: list[str] = []         # years whose margin is not one: operating profit above sales, or nil or negative sales

    def margin(op, rev, e=None):
        if op is None or not rev or no_margin:
            return None
        if op / rev > 1 or rev < 0:          # costs written back, a gain inside operating profit, returns: not a margin (MS1-009)
            if e in ends:
                left_out.append(_label(e))
            return None
        return round(op / rev * 100, 1)
    eps_label = "EPS in $" if cur == "USD" else f"EPS in {cur}"
    to = max(quarter.rows[0], default=None)              # (to the newest with sales, shown or in doubt)
    top, own, made = (stated_again(facts, cs, cur, ends[-1]) for cs in (TOP_LINE + BANK_NET_TOTAL, NET_INCOME[:2], OPERATING + PRETAX))
    ttm_rev, ttm_ni, _, ttm_filed_op, ttm_dep, ttm_op = (twelve_months(t, g, q, to, again) for t, g, q, again in zip(
        ttm.rows, ttm_given.rows, (rev_q, ni_q, op_q, filed_op_q, dep_q, eb_q), (top, own, made, made, False, made)))
    # a sum of twelve months that starts from another figure than the year printed beside it is of another line (Andersen Group's: the whole firm's profit
    # less a year ago's, beside a year of its shareholders' part alone; AATEC's: a year's $8.5 m of a note for $13.2 m)
    ttm_rev, ttm_ni, ttm_filed_op, ttm_op = (None if v is not None and (b := next((x for e, x in r.items() if abs(_days(e, to)) <= 10), None)) is not None and y.get(ends[-1]) is not None
                                             and not _alike(b, y[ends[-1]], 2.5) else v for v, r, y in zip(
        (ttm_rev, ttm_ni, ttm_filed_op, ttm_op), (ttm_year.rows[i] for i in (0, 1, 3, 5)), (rev_a, ni_a, filed_op_a, eb_a)))
    has_ttm = (ttm_rev is not None or ttm_ni is not None) and to > ends[-1]
    ttm_gone = [bool(to and to > ends[-1]) and shown is None and any(abs(_days(e, to)) <= 10 and v is not None for e, v in g.items())
                for shown, g in ((ttm_rev, ttm_given.rows[0]), (ttm_ni, ttm_given.rows[1]), (ttm_op, ttm_given.rows[5]))]
    pl_rows = {"Sales": [_mn(rev_a.get(e)) for e in ends],
               "Operating Profit": [_mn(eb_a.get(e)) for e in ends],
               "OPM %": [margin(eb_a.get(e), rev_a.get(e), e) for e in ends],
               "Depreciation": [_mn(dep_a.get(e)) for e in ends],
               **({OPERATING_INCOME: [_mn(filed_op_a.get(e)) for e in ends]} if not no_margin and any(e in filed_op_a for e in ends) else {}),
               "Net Profit": [_mn(ni_a.get(e)) for e in ends],
               eps_label: [eps_a.get(e) for e in ends]}
    pl_cols = list(cols)
    if has_ttm:
        pl_cols.append("TTM")
        extra = {"Sales": _mn(ttm_rev), "Operating Profit": _mn(ttm_op), "OPM %": margin(ttm_op, ttm_rev),
                 "Depreciation": _mn(ttm_dep), "Net Profit": _mn(ttm_ni), eps_label: None, OPERATING_INCOME: _mn(ttm_filed_op)}
        for k in pl_rows:
            pl_rows[k].append(extra[k])
    # balance sheet at each year end (an instant on the fiscal year's last day)
    bal = {"cols": cols, "rows": {"Equity": [_mn(equity.get(e)) for e in ends], "Borrowings": [_mn(debt.get(e)) for e in ends],
                                  "Fixed Assets": [_mn(ppe.get(e)) for e in ends], "Cash": [_mn(cash.get(e)) for e in ends]}}
    cf = {"cols": cols, "rows": {"Cash from Operating Activity": [_mn(cfo_a.get(e)) for e in ends],
                                 "Cash from Investing Activity": [_mn(cfi_a.get(e)) for e in ends],
                                 "Capex": [_mn(capex_a.get(e)) for e in ends],
                                 "Dividends paid": [_mn(div_a.get(e)) for e in ends]}}
    # ov r43: a bank's quarter whose total is nil or less keeps its column, with the loss it made and no sales (Horizon Bancorp's Sep 2025: a loss
    # of $222 m that would have gone from the page with the sales it doesn't have)
    nil_a, nil_q = sector_below_nil(read_a), sector_below_nil(read_q)
    qends = sorted(set(rev_q) | {e for e in set(nil_q) | quarter.two if e in ni_q} | (in_doubt[0] | quarter.either) - other_calendar)[-12:]           # (one in doubt keeps its column)
    nil_a, nil_q = said_below_nil(nil_a, ni_a, read_a(("Revenues",))), said_below_nil(nil_q, ni_q, flows(facts, ("Revenues",), "quarter", cur))
    below_nil = [_label(e) for e in ends if e in nil_a] + [f"the {_label(e)} quarter" for e in qends if e in nil_q]
    part_a, part_q = [{e for e, v in ifrs_lender_total(r).items() if v is None} for r in (read_a, read_q)]
    in_part = [_label(e) for e in ends if e in part_a and rev_a.get(e) is None] + [f"the {_label(e)} quarter" for e in qends if e in part_q and rev_q.get(e) is None]
    old_sales = [_label(e) for e in ends if e in superseded]
    two_ways = [_label(e) for e in ends if e in year.two] + [f"the {_label(e)} quarter" for e in sorted(quarter.two) if e in ni_q and e >= (qends or [e])[0]]
    fye_month = date.fromisoformat(fiscal_month_end(ends[-1])).month
    quarters = {"cols": [_label(e, fye_month) for e in qends],
                "rows": {"Sales": [_mn(rev_q.get(e)) for e in qends], "Net Profit": [_mn(ni_q.get(e)) for e in qends],
                         "OPM %": [margin(eb_q.get(e), rev_q.get(e)) for e in qends],
                         **({OPERATING_INCOME: [_mn(filed_op_q.get(e)) for e in qends]} if not no_margin and any(e in filed_op_q for e in qends) else {})}}
    stated_apart = {line: [_label(e, fye_month) for e in qends if e in in_doubt[i] and given.rows[i].get(e) is not None and shown.get(e) is None]
                    + ["the last twelve months"] * gone for (line, i, shown), gone, given in zip(
        (("sales", 0, rev_q), ("net profit", 1, ni_q), *([("operating margin", 5, eb_q)] if not no_margin else [])), ttm_gone, [quarter_given] * 3)}
    unsure = [_label(e) for e in ends if e in year.either and ni_a.get(e) is None] + [f"the {_label(e, fye_month)} quarter" for e in qends if e in quarter.either and ni_q.get(e) is None]
    stated_apart["net profit"] = [f"the year to {_label(e)}" for e in ends if e in alone and ni_a.get(e) is None] + stated_apart["net profit"]
    # the latest count on a report's cover page, else the balance sheet's or the year's average. A count from before the
    # latest annual report's year isn't today's: a company with two classes of shares stops giving a single count
    # (Berkshire's cover page last did in 2011), and an old count would put the market value far out. None then.
    fresh = (date.fromisoformat(ends[-1]) - timedelta(days=400)).isoformat()
    shares, cover_was = None, None
    for f in ((facts.get("dei") or {}).get("EntityCommonStockSharesOutstanding") or {}).get("units", {}).get("shares", []):
        if f.get("val") and f["end"] >= fresh and (shares is None or f["end"] >= shares[0]):
            # round 38: the day the count was filed and the count before it, to tell a split the count already has in it (split_since)
            cover_was = {"filed": str(f.get("filed") or ""), "before": shares[1]} if shares else None
            shares = (f["end"], float(f["val"]))
    # a cover-page count from before the latest year's end, while the balance sheet gives every share outstanding at
    # that end: the balance sheet's (R8V-002: Itaú's cover count stopped at one class, 4,958,290,359 ordinary shares,
    # in its 2023 report; its later reports give each class on the cover, which the company facts leave out, and
    # 9,776,104,515 shares of both classes on the balance sheet at the end of 2024)
    from_cover = shares is not None
    if shares and shares[0] < (date.fromisoformat(ends[-1]) - timedelta(days=31)).isoformat():
        held = [f for c in SHARES_HELD for f in _facts(facts, c, "shares")
                if f.get("val") and float(f["val"]) > 0 and not f.get("start") and f.get("end", "") >= ends[-1]]
        if held:
            f = max(held, key=lambda f: (f["end"], f.get("filed") or ""))
            shares, from_cover = (f["end"], float(f["val"])), False
    # the latest year's average number of shares outstanding (treasury shares never count in it), to tell whether a
    # cover page's count left treasury shares out (see net_of_treasury)
    avg = None
    for concept in ("WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageShares"):
        got = [f for f in _facts(facts, concept, "shares") if f.get("val") and f.get("end", "") >= fresh and f.get("fp") in (None, "FY")]
        if got:
            avg = float(max(got, key=lambda f: (f["end"], f.get("filed") or ""))["val"])
            break
    for concept in SHARES if shares is None else ():
        got = [f for f in _facts(facts, concept, "shares") if f.get("val") and f.get("end", "") >= fresh]
        if got:
            f = max(got, key=lambda f: (f["end"], f.get("filed") or ""))
            shares = (f["end"], float(f["val"]))
            break
    # a cover-page count mistyped in the filing's data (Alibaba's 2026 20-F: 18,580,374,278 shares read as 1,858,037,427)
    # is checked against the latest year's profit over its earnings per share, which is restated for any split before
    # the report was issued; more than three times apart, the count the earnings imply is used
    eps_basic = flows(facts, ("EarningsPerShareBasic", "BasicEarningsLossPerShare"), "annual", f"{cur}/shares")
    # (the latest year that has both, within two years: Bradesco's last two reports tag no earnings per share, and its
    # share count is a thousand times its real one, 10.6 trillion, which made a $46 trillion bank, R6V-001)
    recent = (date.fromisoformat(ends[-1]) - timedelta(days=740)).isoformat()
    both = [e for e in sorted(eps_basic) if e >= recent and abs(eps_basic.get(e) or 0) >= 0.05 and ni_a.get(e)]
    last = ends[-1] if ends[-1] in both else (both[-1] if both else ends[-1])
    # ...unless the balance sheet's count at that year's end agrees with it: the earnings imply the year's average, which
    # is far below the year-end count for a company that issued most of its shares during the year (R12-007: Liberty's
    # 8,045,145 average against 25,299,372 shares at the end of 2025 and 28,674,827 on its cover page, a market value of
    # $279M against $1.2B)
    year_end_held = [float(f["val"]) for c in SHARES_HELD for f in _facts(facts, c, "shares")
                     if f.get("val") and float(f["val"]) > 0 and not f.get("start") and f.get("end") == last]
    # ...or unless a report after that year, on a new share basis, agrees with it: a split or reverse split since the annual
    # report changes every count after it, and the year's earnings per share stay on the old basis until the next annual report
    # (lane dat57: CrowdStrike's 4:1 split of July 2026 put 1,023,934,842 shares on its August cover, the year to January 2026
    # implied 250 M, and its market value showed $56.7 bn against $232 bn; SkinHealth's 1:20 reverse split showed $1.94 bn
    # against $107 m). The later count is a quarter's average or a balance sheet's, from a filing other than the cover's own fact
    later = [float(f["val"]) for c in ("WeightedAverageNumberOfSharesOutstandingBasic", "WeightedAverageNumberOfDilutedSharesOutstanding")
             + SHARES_HELD for f in _facts(facts, c, "shares")
             if f.get("val") and float(f["val"]) > 0 and f.get("end", "") > ends[-1] and (f["end"], float(f["val"])) != shares]
    if shares and abs(eps_basic.get(last) or 0) >= 0.05 and ni_a.get(last):
        implied = ni_a[last] / eps_basic[last]
        # (a count that grew, by at most ten times: a thousandfold count is a unit error whatever the balance sheet says)
        agrees = 1 < shares[1] / implied <= 10 and any(0.5 <= shares[1] / h <= 2 for h in year_end_held)
        thousandfold = implied > 0 and any(abs(shares[1] / implied / k - 1) < 0.1 or abs(implied / shares[1] / k - 1) < 0.1
                                           for k in SCALE_SLIP)
        agrees = agrees or (not thousandfold and any(0.5 <= shares[1] / h <= 2 for h in later))
        # data100 (the deck audits' US Homebuilders: OneConstruction's $0.19 m market value beside $49 m of revenue, a ROCE of −1,061%): the
        # year's own average count, which the earnings per share are worked out on, agrees with the cover's count while the earnings per
        # share don't agree with either: the earnings per share are the mistyped figure, never the count (its 2026 20-F tags −84 a share
        # for a $13.2 m loss on 15.7 million shares, −0.84; read as the count, 157,274 shares, a hundredth of its 16 million)
        agrees = agrees or (not thousandfold and avg is not None and avg > 0 and 0.5 <= shares[1] / avg <= 2
                            and not 1 / 3 <= avg / implied <= 3)
        if implied > 0 and not 1 / 3 <= shares[1] / implied <= 3 and not agrees:
            # (dated by the annual report that gave the earnings per share: they are restated for a split before it was filed)
            filed = max((f.get("filed") or "" for c in ("EarningsPerShareBasic", "BasicEarningsLossPerShare")
                         for f in _facts(facts, c, f"{cur}/shares") if f.get("end") == last and f.get("form") in ANNUAL), default="")
            shares = (filed or last, float(round(implied)))
            from_cover = False
    # data100: no figure is built on a share count that every count of the company's own accounts puts more than three times apart (the
    # year's average, its year-end count, a later report's): the page shows no market value then, and says why (stock_pages.cap_problem)
    counts = [c for c in [avg or 0.0, *year_end_held, *later] if c and c > 0]
    shares_apart = bool(shares and counts and not any(1 / 3 <= shares[1] / c <= 3 for c in counts))
    # R213 (Nutanix, Tempus: no market value on any page): the averages tagged in thousands (268,691 for 268,691,000) against a cover count in full,
    # the year's profit over its earnings per share bearing the cover count out
    # Release 230 (McDonald's, Dec 2026: no market value on any page): or tagged in millions (713.4 for 713,400,000), read the same way
    if shares_apart and ni_a.get(last) and abs(eps_basic.get(last) or 0) >= 0.05:
        by_eps = ni_a[last] / eps_basic[last]
        unit = next((k for k in (1e3, 1e6) if any(1 / 3 <= shares[1] / (c * k) <= 3 for c in counts)), None)
        if unit and 1 / 3 <= shares[1] / by_eps <= 3:
            shares_apart, counts = False, [*counts, *(c * unit for c in counts)]
            avg = avg * unit if avg and 1 / 3 <= shares[1] / (avg * unit) <= 3 else avg
    # R213: a count of the company's own accounts within half as much again of the one the market value is worked out on (stock_pages.sales_backed)
    shares_agree = bool(shares and not shares_apart and any(1 / 1.5 <= shares[1] / c <= 1.5 for c in counts))
    eps_by = quarterly(facts, EPS, f"{cur}/shares")
    for e, v in quarterly(facts, EPS[1:2], f"{cur}/shares").items():
        if v < 0 < (eps_by.get(e) or 0) and (ni_q.get(e) or 0) < 0:
            del eps_by[e]           # a loss is a loss a share: a gain a share given beside a basic loss is a sign slip (Equus' $0.70 of Sep 2024)
    out = {"name": subs.get("name") or facts_json.get("entityName") or "", "ratios": {}, "growth": {}, "pros": [], "cons": [],
           "pl": {"cols": pl_cols, "rows": pl_rows}, "balance": bal, "cashflow": cf, "quarters": quarters,
           "more": more_lines(facts, ends, cur, {"op": eb_a, "dep": dep_a, "ni": ni_a, "div": div_a, "equity": equity, "debt": debt, "ppe": ppe}, lender),
           "balance_now": newest_balance(facts, cur, debt, cash, equity, ends[-1] if ends else None),
           "basis": "consolidated", "unit": "$ million" if cur == "USD" else f"{cur} million", "currency": cur, "region": "US",
           "cik": facts_json.get("cik"), "sic": sic, "shares": shares[1] if shares else None, "shares_at": shares[0] if shares else None,
           "fiscal_year_end": subs.get("fiscalYearEnd"),
           "shares_from": "cover" if shares and from_cover else None, "avg_shares": avg, "no_cover_count": not (shares and from_cover),
           "profit_shares": [round(ni_a[e] / eps_basic[e]) for e in sorted(ni_a)[-3:] if abs(eps_basic.get(e) or 0) >= 0.05 and ni_a[e]],
           "outside_owners": any(x[max(x)] for c in OUTSIDE if (x := instants(facts, (c,), cur))),
           **({"cover_was": cover_was} if shares and from_cover and cover_was and cover_was["filed"] else {}),
           **({"shares_apart": True} if shares_apart else {}), **({"shares_agree": True} if shares_agree else {}),
           # (no_cover_count, Release 262: also where the only one is years old, StoneCo's from before its covers gave one per class, or can't be right)
           # the periods the latest figures run to, and earnings per share for the P/E (R7V-002, R7V-003)
           **({"eps_counts_to": day} if (day := counted_to(facts, f"{cur}/shares")) else {}),
           "year_end": ends[-1], "ttm_end": to if has_ttm else None, "eps": eps_ttm(facts, cur, ends[-1], eps_a, to if has_ttm else None),
           # each quarter's diluted EPS from the filings ({quarter end: EPS}), to check and date the results-versus-estimates
           # rows by (DD-030, DD-031), and whether the latest annual report gives an interest expense at all (DD-035)
           "eps_q": {e: round(v, 4) for e, v in sorted(eps_by.items())[-8:] if v is not None},
           # R211: and beside each quarter of the table, for a deck's multiple over time (company_engine/figures/us_long)
           "eps_quarters": [round(eps_by[e], 4) if eps_by.get(e) is not None else None for e in qends],
           "interest_shown": None if lender else any(abs(_days(e, ends[-1])) <= 10 for e in read_a(INTEREST)),
           "industry_path": sic_path(sic, subs.get("sicDescription")) or KIND_PATHS.get(kind or "", []),
           # fix12 (CX2): the exchange each of its tickers is listed on, as the SEC's filing list names it ("AAPL": "Nasdaq")
           "listings": listings(subs),
           "bank": kind is None and lender,
           "kind": kind, "no_revenue": no_revenue, "figure_errors": figure_errors, "sales_untagged": sales_untagged, "profit_untagged": profit_untagged,
           "capex_untagged": capex_untagged, **({"sales_below_nil": below_nil} if below_nil else {}), **({"sales_in_part": in_part} if in_part else {}),
           **({"sales_two_ways": two_ways} if two_ways else {}),
           **({"sales_note": " ".join(x for x in (below_nil_note(below_nil, bool(read_a(INSURER_PREMIUMS))), no_total_note(in_part), two_totals_note(two_ways), superseded_note(old_sales)) if x)}
              if below_nil or in_part or two_ways or old_sales else {}),
           # r60b: the lines the latest year's revenue is read from, named, with its standard (revenue_parts)
           # (None when the year has no revenue read: the key itself says the page was built with this rule, stock_pages.basis_missing)
           # e78: built with the principal revenue line read beside a part of it (principal_lines), so a page built before is built once more
           "rev_rule": PRINCIPAL_RULE,
           **({"stated_apart": {k: v for k, v in stated_apart.items() if v}} if any(stated_apart.values()) else {}),
           **({"restated_note": said} if (said := " ".join(x for x in (stated_apart_note(stated_apart), basis_note_years, either_note(unsure)) if x)) else {}),
           "revenue_basis": {**revenue_parts(facts, ends[-1], rev_a[ends[-1]], cur), "year": _label(ends[-1]),
                             "filer": financial_filer(facts, subs) or ""} if rev_a.get(ends[-1]) else None,
           "url":f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={facts_json.get('cik')}&type=10-K"}
    if no_margin:
        out["margin_note"] = MORTGAGE_REIT if kind == "reit" and not any(ppe.get(e) for e in ends) else NO_MARGIN[kind]
    if left_out and not no_margin:
        years_out = ", ".join(left_out[-4:])
        out["margin_left_out"] = left_out
        out["margin_note"] = (f"Operating margin isn't shown for {years_out}: operating profit came out above sales, or sales were nil "
                              "or negative, as filed (a gain or other income inside operating profit, or returns), so it isn't a margin.")
    if not no_margin and not lender:
        gone, note = ebitda_note(facts, op_a, eb_a, op_q, eb_q, cur)
        if note:
            out["ebitda_note"] = note
        if gone:
            out["ebitda_left_out"] = [_label(e) for e in gone if e in ends]
    if cur != "USD":
        out["currency_name"] = CURRENCY_NAMES.get(cur, cur)
    if subs.get("website"):
        out["website"] = subs["website"]
    if scale_out:
        out["scale_left_out"], out["scale_note"] = scale_out, figure_scale.note(scale_out)
    if said := data_rules.below_nil_note(out):
        out["sales_note"] = " ".join(x for x in (out.get("sales_note"), said) if x)
    return old_quarters.tables(figure_scale.tables_checked(out))


# SIC divisions (the first two digits), so a company's industry reads like the Indian sector › industry path
DIVISIONS = [(1, 9, "Agriculture"), (10, 14, "Resources"), (15, 17, "Construction"), (20, 39, "Manufacturing"),
             (40, 49, "Transportation & Communications"), (50, 51, "Wholesale Trade"), (52, 59, "Retail Trade"),
             (60, 67, "Finance"), (70, 89, "Services"), (91, 99, "Public Administration")]


def sic_path(sic: str, desc: str | None) -> list[str]:
    if not sic.isdigit():
        return []
    two = int(sic[:2])
    div = next((n for a, b, n in DIVISIONS if a <= two <= b), None)
    words = (desc or "").strip().title()
    return [x for x in (div, words) if x]


def documents(subs: dict, days: int = 730) -> list[dict]:
    """The company's annual and quarterly reports and earnings releases from the filing list, newest first:
    [{kind, title, at, url}], like the Indian filings' documents."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    forms, dates, accs, docs = (rec.get(k) or [] for k in ("form", "filingDate", "accessionNumber", "primaryDocument"))
    items = rec.get("items") or [""] * len(forms)
    accepted = [*(rec.get("acceptanceDateTime") or []), *[""] * len(forms)]          # rel225: when it came out (UTC), before the open or after the close
    cik = int(subs.get("cik") or 0)
    cut = date.fromordinal(date.today().toordinal() - days).isoformat()
    out = []
    for form, at, acc, doc, it, took in zip(forms, dates, accs, docs, items, accepted):
        if at < cut:
            break
        kind = ("annual_report" if form in ("10-K", "10-KT", "20-F", "40-F") else "quarterly_report" if form == "10-Q"
                else "earnings_release" if form == "8-K" and "2.02" in str(it) else None)
        if not kind:
            continue
        folder = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}"
        out.append({"kind": kind, "title": {"annual_report": f"Annual report ({form})", "quarterly_report": "Quarterly report (10-Q)",
                                            "earnings_release": "Earnings release (8-K)"}[kind],
                    "at": at, "url": f"{folder}/{doc}", "folder": folder + "/", "form": form,
                    **({"accepted": took} if took and kind == "earnings_release" else {})})
    return sorted(out, key=lambda d: d["at"], reverse=True)


_DISPLAY = re.compile(r"^(.*?)\s+\(([^()]*)\)\s+\(CIK\s*(\d+)\)\s*$")


def earnings_hits(raw: dict) -> list[dict]:
    """The earnings releases (8-K with item 2.02) in one page of the SEC's filing search: [{symbol, name, cik, at, url}],
    the company's first ticker as the SEC lists it (DE-025). A filer with no ticker (a private issuer of listed bonds)
    and an amendment (8-K/A) are left out."""
    out = []
    for h in (((raw or {}).get("hits") or {}).get("hits")) or []:
        s = (h or {}).get("_source") or {}
        if s.get("file_type") != "8-K" or "2.02" not in (s.get("items") or []):
            continue
        m = _DISPLAY.match(str((s.get("display_names") or [""])[0]))
        at = str(s.get("file_date") or "")[:10]
        if not m or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", at):
            continue
        tickers = [t.strip().upper() for t in m.group(2).split(",") if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", t.strip().upper())]
        common = [t for t in tickers if not non_common(t)] or tickers
        if not common:
            continue
        cik = int(m.group(3))
        accn, _, doc = str(h.get("_id") or "").partition(":")
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{doc}" if accn and doc else None
        out.append({"symbol": price_symbol(common[0]), "name": m.group(1).strip(), "cik": cik, "at": at, "url": url})
    return out


SUCCESSOR_FORMS = ("8-K12B", "8-K12G3")          # a listed company put under a new holding company (its shares now the new one's)


def successor_hits(raw: dict) -> list[dict]:
    """e77: the filers of a holding-company succession (8-K12B, 8-K12G3) in one page of the SEC's filing search: [{symbol, cik}], each
    filer with a common-stock ticker as the SEC lists it (the new holding company), once each."""
    out, seen = [], set()
    for h in (((raw or {}).get("hits") or {}).get("hits")) or []:
        s = (h or {}).get("_source") or {}
        if str(s.get("file_type") or s.get("form") or "") not in SUCCESSOR_FORMS:
            continue
        for d in s.get("display_names") or []:
            m = _DISPLAY.match(str(d or ""))
            if not m:
                continue
            tickers = [t.strip().upper() for t in m.group(2).split(",") if re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,11}", t.strip().upper())]
            common = [t for t in tickers if not non_common(t)]
            if common and int(m.group(3)) not in seen:
                seen.add(int(m.group(3)))
                out.append({"symbol": price_symbol(common[0]), "cik": int(m.group(3))})
    return out


class SEC(Source):
    name = "The SEC"

    def __init__(self, transport: httpx.BaseTransport | None = None):
        super().__init__("https://data.sec.gov", per_minute=300, burst=8, transport=transport, timeout=30,
                         headers={"User-Agent": UA, "Accept": "application/json"})
        self._built = SizedDict(max_items=300, max_bytes=64 * 1024 * 1024)   # built companies, bounded in memory
        self._build_lock = threading.Lock()
        self._business_lock = threading.Lock()                               # one annual report's front read at a time (business)

    def _json(self, url: str) -> dict:
        """One uncached call: company facts run to megabytes, so the result is cached once built, not raw."""
        if time.time() < self._down_until:
            raise SourceError(self.name, f"{self.name} isn't answering right now. Try again in a minute.", busy=True)
        if not self.limit.take():
            raise SourceError(self.name, f"{self.name} is busy (our rate limit). Try again in a minute.", busy=True)
        try:
            try:
                r = self.http.get(url)
            except httpx.HTTPError as e:
                raise SourceError(self.name, f"Couldn't reach {self.name.replace('The ', 'the ', 1)} ({e.__class__.__name__}).", busy=True) from None
            self.check(r)
            try:
                out = r.json()
            except ValueError:
                raise SourceError(self.name, f"{self.name} sent something that isn't data.", busy=True) from None
        except SourceError as e:
            self._failed(e.busy)
            raise
        self._failed(False, ok=True)
        return out

    def tickers(self) -> dict[str, dict]:
        """{TICKER: {cik, name}} for every company filing with the SEC; refreshed daily."""
        hit = self.cache.get("tickers")
        if hit is not None:
            return hit
        raw = self._json("https://www.sec.gov/files/company_tickers.json")
        out = {}
        for row in (raw.values() if isinstance(raw, dict) else raw):
            t = str(row.get("ticker") or "").upper()
            if t and row.get("cik_str") is not None:
                out.setdefault(t, {"cik": int(row["cik_str"]), "name": row.get("title") or t})
        if not out:
            raise SourceError(self.name, "The SEC's list of companies came back empty.", busy=True)
        self.cache.set("tickers", out, 86400)
        return out

    def listing(self, symbol: str) -> dict:
        """{"cik", "name"} for a ticker as exchanges and quote screens write it: share classes and preferred series with
        a dot, a dash or a slash (BRK.B, BRK-B, BRK/B), the way the SEC's list writes them (BRK-B)."""
        sym = re.sub(r"[^A-Z0-9.\-/]", "", symbol.upper())
        names = self.tickers()
        pref = re.sub(r"[./-]PR?([A-Z]?)$", r"-P\1", sym)           # preferred series: BAC.PRL, BAC/PL → BAC-PL
        hit = next((names[t] for t in dict.fromkeys((sym, *(re.sub(r"[./-]", x, sym) for x in "-."), pref))
                    if t in names), None)
        if not hit:
            raise SourceError(self.name, f"{sym} isn't a company that files with the SEC (funds and most foreign companies don't).")
        return hit

    def cik(self, symbol: str) -> int:
        """The company's SEC number for a ticker (see listing)."""
        return self.listing(symbol)["cik"]

    SEARCH = "https://efts.sec.gov/LATEST/search-index"
    SEARCH_PAGES = 8                  # 100 filings a page: a busy reporting day files 300 to 400 8-Ks

    def earnings_filed(self, day: date, ttl: float = 3600) -> list[dict]:
        """Every earnings release (8-K, item 2.02) filed on one day, from the SEC's filing search: the results that
        are out, for the whole market in a few calls (DE-025). See earnings_hits."""
        key = ("earnings8k", day.isoformat())
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        out, seen = [], set()
        for page in range(self.SEARCH_PAGES):
            raw = self._json(f"{self.SEARCH}?forms=8-K&dateRange=custom&startdt={day.isoformat()}&enddt={day.isoformat()}&from={page * 100}")
            for x in earnings_hits(raw):
                if (x["symbol"], x["at"]) not in seen:
                    seen.add((x["symbol"], x["at"]))
                    out.append(x)
            hits = (raw.get("hits") or {}) if isinstance(raw, dict) else {}
            total = ((hits.get("total") or {}).get("value")) or 0
            if len(hits.get("hits") or []) < 100 or (page + 1) * 100 >= total:
                break
        self.cache.set(key, out, ttl)
        return out

    def submissions(self, cik: int, fresh: bool = False) -> dict:
        """The company's details and recent filing list, cached six hours (`fresh` asks again, for a results day)."""
        key = ("subs", cik)
        hit = None if fresh else self.cache.get(key)
        if hit is None:
            hit = self._json(f"/submissions/CIK{cik:010d}.json")
            recent = dict((hit.get("filings") or {}).get("recent") or {})
            keep = ("form", "filingDate", "accessionNumber", "primaryDocument", "items")
            # the recent list holds a year or the last thousand filings: a bank filing notes every day fills it in months,
            # leaving its 10-K and 10-Qs in the next page of the list, which is read too when the list stops short
            older = ((hit.get("filings") or {}).get("files") or [{}])[0].get("name")
            cut = (date.today() - timedelta(days=2 * 366)).isoformat()
            if older and recent.get("filingDate") and min(recent["filingDate"]) > cut:
                try:
                    more = self._json(f"/submissions/{older}")
                    n = len(more.get("form") or [])
                    for k in keep:
                        recent[k] = list(recent.get(k) or []) + list(more.get(k) or [""] * n)
                except SourceError:
                    pass                          # the recent list alone, rather than nothing
            # (data100: and its former names, so facts named for an earlier name of its own are its own: own_name)
            hit = {**{k: hit.get(k) for k in ("cik", "name", "sic", "sicDescription", "fiscalYearEnd", "website", "tickers", "formerNames")},
                   "foreign": foreign_filer(hit), "filings": {"recent": {k: recent.get(k) for k in keep}}}
            self.cache.set(key, Packed.value(hit), 6 * 3600)          # a thousand filings' lines: half a megabyte as lists, 30 KB packed
        return hit

    def document(self, url: str, limit: int = 25 * 1024 * 1024) -> str:
        """The text of one document in the SEC's archive (www.sec.gov only), cached for a week."""
        from urllib.parse import urlparse
        if urlparse(url).hostname != "www.sec.gov" or not urlparse(url).path.startswith("/Archives/"):
            raise SourceError(self.name, "That isn't a document in the SEC's archive.")
        hit = self.cache.get(("doc", url))
        if hit is not None:
            return hit
        if not self.limit.take():
            raise SourceError(self.name, f"{self.name} is busy (our rate limit). Try again in a minute.", busy=True)
        try:
            with self.http.stream("GET", url) as r:
                self.check(r)
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > limit:
                        raise SourceError(self.name, "The filing is too large to read here.")
        except httpx.HTTPError as e:
            raise SourceError(self.name, f"Couldn't reach {self.name.replace('The ', 'the ', 1)} ({e.__class__.__name__}).", busy=True) from None
        raw = bytes(buf).decode("utf-8", "replace")
        text = html_text(raw) if "<" in raw[:2000] else raw
        self.cache.set(("doc", url), text, 7 * 86400)
        return text


    def annual(self, d: dict) -> str:
        """A 10-K cut down to what an investor reads first: the business, the risk factors and management's discussion."""
        full = self.document(d["url"])
        parts = [(k, section(full, *SECTIONS[k])) for k in ("business", "risks", "mdna")]
        out = "\n\n".join(f"[{k.upper()}]\n{v}" for k, v in parts if len(v) > 500)
        return out or full[:120000]


    def business(self, subs: dict) -> dict | None:
        """{"text", "form", "filed", "url"}: what the company says it does at the start of the business part of its latest annual report
        (business_opening), or None when it has filed none or the part isn't found. Only the front of the report is read (BUSINESS_BYTES),
        one report at a time, and the few lines are kept for a month, never the report."""
        f = latest_filing(subs, BUSINESS_FORMS)
        if not f or not f["doc"]:
            return None
        url = f"https://www.sec.gov/Archives/edgar/data/{int(subs.get('cik') or 0)}/{f['accn'].replace('-', '')}/{f['doc']}"
        hit = self.cache.get(BUSINESS_KEY + (url,))
        if hit is not None:
            return hit or None
        with self._business_lock:
            if not self.limit.take():
                raise SourceError(self.name, f"{self.name} is busy (our rate limit). Try again in a minute.", busy=True)
            try:
                with self.http.stream("GET", url) as r:
                    self.check(r)
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf += chunk
                        if len(buf) >= BUSINESS_BYTES:
                            break
            except httpx.HTTPError as e:
                raise SourceError(self.name, f"Couldn't reach {self.name.replace('The ', 'the ', 1)} ({e.__class__.__name__}).", busy=True) from None
            text = business_opening(report_lines(bytes(buf).decode("utf-8", "replace")))
        out = {"text": text, "form": f["form"], "filed": f["filed"], "url": url} if text else {}
        self.cache.set(BUSINESS_KEY + (url,), out, 30 * 86400)
        return out or None

    def release_doc(self, d: dict) -> tuple[str, str]:
        """(link, text) of an earnings 8-K's press release: the exhibit 99 file in the filing's folder (the 8-K itself
        is a cover page), so quotes link to the release they came from."""
        idx = self._json(d["folder"] + "index.json")
        names = [i.get("name", "") for i in ((idx.get("directory") or {}).get("item") or [])]
        ex = [n for n in names if re.search(r"ex-?99", n, re.I) and n.lower().endswith((".htm", ".html", ".txt"))]
        if not ex:
            # m53 (R53): many filers name the release by its subject ("pypl3q-26earningsrelease.htm", "deltaairlinesannouncessept.htm"), not
            # "ex99", and the 8-K cover was read in its place (no figure of the release in the filings index): the one other document of the
            # folder is the release; with none, or more than one, the cover as before
            own = d["url"].rsplit("/", 1)[-1].lower()
            ex = [n for n in names if n.lower().endswith((".htm", ".html")) and n.lower() != own and not re.match(r"r\d+\.htm", n, re.I)
                  and "-index" not in n.lower()]
            ex = ex if len(ex) == 1 else []
        url = d["folder"] + sorted(ex)[0] if ex else d["url"]
        return url, self.document(url)

    def release(self, d: dict) -> str:
        return self.release_doc(d)[1]

    def predecessor(self, cik: int, subs: dict, symbol: str = "") -> tuple[int, dict] | None:
        """The company a new holding company took over from, when the listed company was put under one (Exxon Mobil
        under ExxonMobil Holdings in 2026, filed as an 8-K12B): its own filings carry the years of results. Found among
        the filers of the new company's documents (the old company files the first reports for it), as the one with
        annual reports, the same industry code and the same name before its legal ending."""
        rec = ((subs.get("filings") or {}).get("recent") or {})
        # the filers of its periodic reports first (a company files those itself), then of its other own forms
        order = ("10-Q", "10-K", "11-K", "3", "4", "8-K")
        filers = [int(a.split("-")[0]) for f, a in sorted(zip(rec.get("form") or [], rec.get("accessionNumber") or []),
                                                          key=lambda x: order.index(x[0]) if x[0] in order else 99)
                  if f in order and a and a.split("-")[0].isdigit()]
        stem = lambda n: re.sub(r"[^a-z]", "", str(n).lower())[:6]        # noqa: E731
        # Release 230 (Sysco Holdings Corp, Dec 2026: "registered recently" on Sysco's page): the registrant the S&P 500's list names for its
        # ticker, when that one trades under no ticker of its own now: the same company before the holding company
        from ..universes import sp500_ciks
        # (Release 234: `symbol`, the ticker asked for, too: a new registrant's own filing list names no ticker in its first weeks)
        listed = {c for t in [*(subs.get("tickers") or []), symbol] if (c := sp500_ciks().get(str(t).upper())) and c != cik}
        filers = [*listed, *filers]
        for other in list(dict.fromkeys(f for f in filers if f != cik))[:4]:
            try:
                old = self.submissions(other)
            except SourceError as e:
                if e.busy:
                    raise
                continue
            same = str(old.get("sic") or "") == str(subs.get("sic") or "") or other in listed and not old.get("tickers")
            first = lambda n: re.sub(r"[^a-z]", "", (str(n).lower().split() or [""])[0])       # noqa: E731
            if other in listed and same and _forms(old) & {"10-K", "20-F", "40-F"} and len(first(old.get("name"))) >= 4 \
                    and first(old.get("name")) == first(subs.get("name")):
                return other, old                 # ("Sysco Corp" and "Sysco Holdings Corp": the six letters below run into the ending)
            if (_forms(old) & {"10-K", "20-F", "40-F"} and same
                    and stem(old.get("name")) == stem(subs.get("name")) and len(stem(subs.get("name"))) >= 4):
                return other, old
        return None

    @staticmethod
    def index_registrant(cik: int, subs: dict, symbol: str = "") -> bool:
        """Release 230: whether the S&P 500's list gives a ticker of this registrant to another one (a holding company put over it since)."""
        from ..universes import sp500_ciks
        known = sp500_ciks()
        return any(known.get(str(t).upper()) not in (None, cik) for t in [*(subs.get("tickers") or []), symbol])

    REPORTING_TTL = 7 * 86400

    def reporting_name(self, symbol: str) -> str:
        """e77 (owner, 18 Nov: "Exxon Mobil Corporation"; the R76 US Oil and gas deck still printed "ExxonMobil Holdings Corp" from a page
        stored before r69e kept the registrant): the name of the registrant whose reports a company's figures are, when the listed company
        is a new holding company put over it (8-K12B, 8-K12G3: see predecessor), as that registrant's filings name it (company facts'
        entityName, the name company() gives the page); "" for any other company. Cached a week, a company with none too, and shared with
        company(), so a page build and this read ask the SEC once."""
        cik = self.cik(symbol)
        key = ("reporting", cik)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        subs = self.submissions(cik)
        name = ""
        before = self.predecessor(cik, subs) if _forms(subs) & set(SUCCESSOR_FORMS) else None
        if before:
            old = self._json(f"/api/xbrl/companyfacts/CIK{before[0]:010d}.json")
            name = str(old.get("entityName") or (before[1] or {}).get("name") or "").strip()
        self.cache.set(key, name, self.REPORTING_TTL)
        return name

    SUCCESSION_DAYS = 3 * 366         # how far back a holding-company succession is looked for
    SUCCESSION_MOST = 40              # successions worked out in one call (each kept a week): the rest on the next day's

    def successor_names(self, listed: dict | None = None, today: date | None = None, skip=()) -> dict[str, dict]:
        """e77: {symbol: {"name": the reporting registrant's name, "" for none, "listed": the listed name}} of the listed companies put
        under a new holding company in the last SUCCESSION_DAYS, from the SEC's filing search for the succession forms (a page or a few)
        and, for each such filer, reporting_name: at most SUCCESSION_MOST not yet kept here are asked in one call, so a day's read is
        bounded. `listed`: {symbol: listed name} (the SEC's ticker list when not given); a filer not on it is left out, and so is one in
        `skip` (checked lately, its answer kept by the caller)."""
        today = today or date.today()
        listed = listed if listed is not None else {t: v.get("name") for t, v in self.tickers().items()}
        start = (today - timedelta(days=self.SUCCESSION_DAYS)).isoformat()
        hits, asked, out = [], 0, {}
        for page in range(self.SEARCH_PAGES):
            raw = self._json(f"{self.SEARCH}?forms={','.join(SUCCESSOR_FORMS)}&dateRange=custom&startdt={start}"
                             f"&enddt={today.isoformat()}&from={page * 100}")
            hits += successor_hits(raw)
            got = ((raw or {}).get("hits") or {}) if isinstance(raw, dict) else {}
            total = ((got.get("total") or {}).get("value")) or 0
            if len(got.get("hits") or []) < 100 or (page + 1) * 100 >= total:
                break
        for h in {h["symbol"]: h for h in hits}.values():
            s = h["symbol"]
            if s not in listed or s in skip:
                continue
            try:
                kept = self.cache.get(("reporting", self.cik(s)))
            except SourceError:
                continue
            if kept is None:
                if asked >= self.SUCCESSION_MOST:
                    continue
                asked += 1
                try:
                    kept = self.reporting_name(s)
                except SourceError as e:
                    if e.busy:
                        break
                    continue
            same = " ".join(str(kept).split()).lower() == " ".join(str(listed.get(s) or "").split()).lower()
            out[s] = {"name": "" if same else str(kept or ""), "listed": str(listed.get(s) or "")}
        return out

    def ads(self, subs: dict) -> dict | None:
        """{"ratio", "ads", "form", "url"} from the latest annual report of a foreign company, whose US shares may be
        depositary shares (see ads_ratio); None for a US company or when the report can't be read. Cached a month."""
        rec = ((subs.get("filings") or {}).get("recent") or {})
        forms = rec.get("form") or []
        i = next((i for i, f in enumerate(forms) if f in ("20-F", "10-K", "40-F")), None)
        if i is None or forms[i] != "20-F" and not subs.get("foreign"):
            return None
        acc, doc = rec["accessionNumber"][i], (rec.get("primaryDocument") or [""] * len(forms))[i]
        url = f"https://www.sec.gov/Archives/edgar/data/{int(subs.get('cik') or 0)}/{acc.replace('-', '')}/{doc}"
        hit = self.cache.get(("ads", 2, url))              # 2: Release 234, a preferred series' depositary shares left out
        if hit is not None:
            return hit
        # a foreign company's report that couldn't be read now: said, so its market value isn't taken on trust (R6V-001)
        unread = {"ratio": None, "ads": None, "unread": True, "form": forms[i], "url": url}
        if not self.limit.take():
            return unread
        try:
            with self.http.stream("GET", url) as r:
                self.check(r)
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > 60 * 1024 * 1024:
                        break
        except (httpx.HTTPError, SourceError):
            return unread
        text = filing_text(bytes(buf).decode("utf-8", "replace"))
        out = {**ads_ratio(text), "treasury": treasury_held(text), "form": forms[i], "url": url}
        self.cache.set(("ads", 2, url), out, 30 * 86400)
        return out

    def filing_data(self, cik: int, filing: dict) -> dict | None:
        """{"facts": its figures without dimensions in the company facts' shape, "classes": class_shares} from one
        filing's own XBRL instance ({"form", "accn", "filed", "doc"}), cached a month by filing; {} when the filing has
        none, None when it can't be read right now (the rate limit, the SEC down)."""
        acc, doc = filing["accn"], filing["doc"]
        key = ("instance", acc, int(cik))          # data100: one combined report is read for each of its registrants apart
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        # this read decides whether a company's newest year is on its page at all (R10V-002): it waits for the SEC's rate
        # limit longer than a listing call does, instead of giving the company up for the hour
        if not doc.lower().endswith((".htm", ".html")) or not self.limit.take(max_wait=30.0):
            return None
        url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{re.sub(r'[.]html?$', '', doc)}_htm.xml"
        try:
            with self.http.stream("GET", url) as r:
                if r.status_code == 404:          # not an inline XBRL filing: nothing to read, not a fault
                    # ...unless the filing is days old: its data file is made some time after it is filed, so a 404 then is
                    # asked again within the hour, not kept for a month
                    new = (date.today() - date.fromisoformat(str(filing.get("filed") or "2000-01-01")[:10])).days < 4
                    self.cache.set(key, {}, 3600 if new else 30 * 86400)
                    return {}
                self.check(r)
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > 80 * 1024 * 1024:
                        raise SourceError(self.name, "The filing's data is too large to read here.")
            inst = instance(bytes(buf).decode("utf-8", "replace"))
        except (httpx.HTTPError, SourceError, ValueError) as e:
            print("SEC filing data:", acc, str(e)[:120])
            return None
        member, reg = own_member(inst, cik)
        out = {"facts": instance_facts(inst, filing["form"], filing["filed"], acc, cik), "classes": {} if member is not None else class_shares(inst),
               "cover_shares": cover_shares(inst, cik)}
        if member is not None:
            # data100: a registrant filed in another company's combined report: whose report it is, and the symbols its own cover lists
            out["filed_with"] = {"cik": int(reg["main"]), "name": reg["names"].get(reg["main"]) or "",
                                 "listed": sorted(set(reg["symbols"].get(int(cik)) or [])), "own": bool(member)}
        self.cache.set(key, out, 30 * 86400)
        return out

    def with_latest_annual(self, cik: int, subs: dict, facts_json: dict) -> dict:
        """The company facts with the latest annual report's own figures added when the SEC's facts don't have them
        yet (R7V-003: TSMC's and Ecopetrol's 20-F of April 2026, filed under the 2025 IFRS taxonomy, aren't in them;
        R8V-003: Toyota's and Infosys's of June 2026, March years, and BHP's of August 2026, a June year). A report
        that couldn't be read just now (the rate limit, the SEC busy) is marked "annual_unread" with its filing, so the
        company is built again soon rather than kept a year behind for the day."""
        filing = latest_filing(subs, ANNUAL_FORMS)
        if not filing or has_filing(facts_json, filing["accn"]):
            return facts_json
        got = self.filing_data(cik, filing)
        if got is None:
            return {**facts_json, "annual_unread": filing}
        if not got.get("facts"):
            return facts_json
        return merge_facts({"facts": got["facts"]}, facts_json)

    def with_latest_quarters(self, cik: int, subs: dict, facts_json: dict) -> dict:
        """R211 (the live US decks: NextEra's and Prologis's latest quarter "Mar 2026" in December, their reports for June and September
        filed): the company facts with the figures of the quarterly reports they lack. The SEC's facts leave out some filers' newest reports,
        those of a combined report first (NextEra with Florida Power & Light, Prologis with its partnership, Duke with its utilities): each
        10-Q of the last QUARTER_DAYS days not in them is read from its own data file, as the annual report is (with_latest_annual), at most
        QUARTER_READS of them, and cached by filing; a company whose facts are whole costs no read. A report that can't be read just now marks
        the facts "quarters_unread" with its filing day, so the company is built again soon."""
        due = missing_quarters(subs, facts_json)
        unread = ""
        for f in due:
            got = self.filing_data(cik, f)
            if got is None:
                unread = max(unread, f["filed"])
            elif got.get("facts") and not got.get("filed_with"):
                facts_json = {**merge_facts({"facts": got["facts"]}, facts_json),
                              **({"annual_unread": facts_json["annual_unread"]} if facts_json.get("annual_unread") else {})}
        return {**facts_json, "quarters_unread": unread} if unread else facts_json

    def filed_with(self, cik: int, subs: dict, facts_json: dict | None) -> tuple[dict | None, dict | None]:
        """data100 (the deck audits: Connecticut Light & Power's and NSTAR Electric's pages, and every theme reading them, showed Eversource's
        revenue, profit and balance sheet, and a market value of a preferred share's price times Eversource's 375 million shares): (the
        facts to build a company from, {"cik", "name", "listed", "own"} of the combined report it files in, or None). A subsidiary filing its
        annual report in its parent's combined report has no figures of its own in the SEC's company facts: they hold nothing, or the
        parent's figures and cover (NSTAR Electric's name there is "EVERSOURCE ENERGY", its share count Eversource's). Such a company is
        built from its own figures in its reports alone, those under its LegalEntityAxis member in the latest annual report and the
        quarterly report after it. Asked only when the company facts lack the latest annual report or carry another registrant's name,
        so a company whose facts are its own costs no read."""
        filing = latest_filing(subs, ANNUAL_FORMS)
        if not filing or facts_json is not None and has_filing(facts_json, filing["accn"]) and own_name(facts_json, subs):
            return facts_json, None
        got = self.filing_data(cik, filing)
        if not got or not got.get("filed_with"):
            return facts_json, None
        facts = {"facts": got.get("facts") or {}}
        for q in missing_quarters(subs, facts) if facts["facts"] else []:      # R211: every quarter since, not the latest alone
            gq = self.filing_data(cik, q)
            if gq and gq.get("filed_with") and gq.get("facts"):
                facts = merge_facts(facts, {"facts": gq["facts"]})
        return {"cik": cik, "entityName": subs.get("name") or "", "facts": facts["facts"]}, got["filed_with"]

    COVER_STALE_DAYS = 150          # a cover page counts the shares within weeks of its filing (a 20-F at its year end, filed up to four months on)

    def newest_cover(self, cik: int, subs: dict, p: dict) -> dict:
        """`p` with the share count its newest report's cover page gives, when the one it has is far older than that report. The company
        facts stop at the last cover page that gave a single count, so a company that began to give one per class kept the old one (Release
        239, Skydance: 1,071,666,977 shares of November 2025, its Warner Bros. purchase of October 2026 paid in new ones). As it is when the
        report can't be read, gives a count less than half or more than ten times the one it has (one class of several, or a unit slip), or
        gives several classes of a company with more than one listed (class_shares weighs those). Release 246: a report the SEC was too busy to
        give just then marks the company "cover_unread" with its filing day, so it is built again within the hour, not a day later."""
        rep, at = latest_filing(subs, ANNUAL_FORMS + ("10-Q",)), str(p.get("shares_at") or "")
        if not rep or not at or str(rep.get("filed") or "")[:10] <= (date.fromisoformat(at) + timedelta(days=self.COVER_STALE_DAYS)).isoformat():
            return p
        got = self.filing_data(cik, rep)
        if got is None and str(rep.get("doc") or "").lower().endswith((".htm", ".html")):       # (one with no data file to read is read never)
            return {**p, "cover_unread": str(rep["filed"])[:10]}
        cs = (got or {}).get("cover_shares")
        if not cs or cs.get("treasury") or cs.get("end", "") <= at or not 0.5 <= cs["value"] / p["shares"] <= 10:
            return p
        if cs.get("classes", 0) > 1 and len([t for t in subs.get("tickers") or [] if not non_common(t)]) > 1:
            return p
        return {**p, "shares": cs["value"], "shares_from": "cover", "shares_at": cs["end"]}

    def first_shares(self, symbol: str) -> dict | None:
        """{"shares", "shares_from", "shares_at"} of a company whose annual results can't be shown yet (listed or spun off within the year:
        NO_RESULTS' FIRST_YEAR), from the cover page of its newest 10-Q or 10-K, so its market value is on its page as every other company's
        is (Release 239: Honeywell Aerospace and Vylor, $55 and $45 billion on their page in the app, none on the public page and the market
        map). None when the report can't be read or gives none, when its own average share count for the period is more than three times
        apart (a unit slip), or when it has several listed classes (which may not be worth the same)."""
        cik = self.cik(symbol)
        if not cik:
            return None
        subs = self.submissions(cik)
        rep = latest_filing(subs, ("10-K", "10-Q"))
        got = (self.filing_data(cik, rep) if rep else None) or {}
        cs = got.get("cover_shares")
        if not cs or cs.get("classes", 0) > 1 and len([t for t in subs.get("tickers") or [] if not non_common(t)]) > 1:
            return None
        avg = [f for f in _facts(got.get("facts") or {}, "WeightedAverageNumberOfSharesOutstandingBasic", "shares") if f.get("val")]
        if avg and not 1 / 3 <= cs["value"] / float(max(avg, key=lambda f: f["end"])["val"]) <= 3:
            return None
        return {"shares": cs["value"], "shares_from": "cover", "shares_at": cs["end"]}

    def classes(self, cik: int, subs: dict) -> dict[str, float]:
        """{ticker: shares counted in that ticker's class} for a company with several classes of common stock, from
        its latest report's cover page (see class_shares); {} for one class or when it can't be read now."""
        filing = latest_filing(subs, ANNUAL_FORMS + ("10-Q",))
        got = self.filing_data(cik, filing) if filing else None
        return dict((got or {}).get("classes") or {})

    def facts_of(self, cik: int, subs: dict, symbol: str = "") -> dict:
        """R211: everything a company's figures are read from: {"facts": the SEC's company facts with its predecessor's (a new holding
        company's), its own of a combined report, and the newest annual and quarterly reports they lack (None without any), "before":
        predecessor(), "filed_with": filed_with()'s, "reporting_name": the predecessor registrant's own name}. The one reader of a company's
        facts, for its page and for its decks' filed lines (company_engine/figures/us_lines)."""
        try:
            facts = self._json(f"/api/xbrl/companyfacts/CIK{cik:010d}.json")
        except SourceError as e:
            if e.busy:
                raise
            facts = None
        # (Release 230: or a registrant with no annual report yet whose ticker the S&P 500's list gives another registrant: see predecessor)
        moved = not _forms(subs) & {"10-K", "20-F", "40-F"} and self.index_registrant(cik, subs, symbol)
        before = self.predecessor(cik, subs, symbol) if _forms(subs) & {"8-K12B", "8-K12G3"} or moved else None
        reporting_name = ""
        if before:                            # the years before a new holding company took over: the old company's
            try:
                old = self._json(f"/api/xbrl/companyfacts/CIK{before[0]:010d}.json")
                # r69e (owner, 18 Nov: XOM shown as "ExxonMobil Holdings Corp"): the company whose reports the figures are, the
                # registrant that still files them, named as its own filings name it (dei EntityRegistrantName: "Exxon Mobil
                # Corporation"), never the new holding company's interim name
                reporting_name = str(old.get("entityName") or (before[1] or {}).get("name") or "").strip()
                self.cache.set(("reporting", cik), reporting_name, self.REPORTING_TTL)      # e77: reporting_name's, asked once
                facts = merge_facts(old, facts) if facts else old
            except SourceError as e:
                if e.busy:
                    raise
        # data100: a subsidiary filing in its parent's combined report is built from its own figures alone (filed_with)
        facts, own = (facts, None) if before else self.filed_with(cik, subs, facts)
        if facts is not None and not own:
            facts = self.with_latest_quarters(cik, subs, self.with_latest_annual(cik, subs, facts))
            if before:                        # the old company's last reports before the new one's first
                facts = self.with_latest_quarters(before[0], before[1], facts)
        return {"facts": facts, "before": before, "filed_with": own, "reporting_name": reporting_name}

    def company(self, symbol: str) -> dict:
        """The company's numbers in the deep dive's shape (cached six hours), with its filing list under "filings"."""
        cik = self.cik(symbol)
        with self._build_lock:
            hit = self._built.get(str(cik))
        if hit and time.time() - hit[0] < 6 * 3600:
            if hit[1] is None:             # no results to show, found a moment ago: the same reason again
                raise NoNumbers(self.name, hit[2])
            return for_symbol(hit[1], symbol)
        try:
            try:
                subs = self.submissions(cik)
            except SourceError as e:
                if e.busy:
                    raise
                subs = {}                         # no filing list on record: classified from the ticker alone
            got = self.facts_of(cik, subs, symbol)
            facts, before, filed_with, reporting_name = got["facts"], got["before"], got["filed_with"], got["reporting_name"]
            if facts is None:                     # no figures filed as data at all
                raise NoNumbers(self.name, no_results(subs, None, symbol))
            if filed_with and not facts.get("facts"):
                raise NoNumbers(self.name, f"Its annual report is filed in {proper(filed_with['name']) or 'another company'}'s combined report, "
                                           "which gives no figures of its own.")
            p = build(facts, subs, symbol=symbol.upper())
            from .. import standing_check
            for q in standing_check.asked(p):
                print("standing check:", symbol.upper(), q)
            if filed_with:
                p["filed_with"] = {"cik": filed_with["cik"], "name": proper(filed_with["name"])}
                if not filed_with.get("listed"):
                    # its common shares aren't listed (its report's cover names no trading symbol of its own: its parent holds them), so
                    # the price of what its symbol trades (a preferred share, a note) times them is no market value of it
                    p.update(shares=None, shares_from=None, cap_why="subsidiary")
            if reporting_name:
                p["name"], p["registrant"] = reporting_name, p.get("name") or ""
            if facts.get("annual_unread"):
                p["annual_unread"] = str(facts["annual_unread"].get("filed") or "")[:10] or True
            if facts.get("quarters_unread"):
                p["quarters_unread"] = facts["quarters_unread"]
            latest = latest_filing(subs, ANNUAL_FORMS)
            if latest:
                p["annual_filed"] = latest["filed"]       # the page tells a table a year behind its newest report (annual_behind)
                p["annual_form"] = latest["form"]         # R46: and which report it is (10-K, 20-F, 40-F), for a theme's figure source record
            if p.get("shares") is None and latest and not filed_with:
                # no share count in the SEC's facts (a cover page that gives one per class or per kind of security, which
                # the facts leave out): the count on the newest annual report's cover page (R10V-004: Baidu, BP)
                got = self.filing_data(cik, latest)
                cs = (got or {}).get("cover_shares")
                if cs and cs.get("end", "") >= (date.fromisoformat(p["year_end"]) - timedelta(days=400)).isoformat():
                    p["shares"], p["shares_from"], p["shares_at"] = cs["value"], "cover", cs.get("end") or p.get("shares_at")
                    if cs.get("treasury"):         # a count of the shares issued: net of those held in treasury (R12-005)
                        p = net_of_treasury({**p, "avg_shares": p.get("avg_shares") or cs.get("avg")}, cs["treasury"])
            elif p.get("no_cover_count") and len([t for t in subs.get("tickers") or [] if not non_common(t)]) <= 1:
                # a count from the accounts, not a cover page: a cover page that gives one count per class (the listed Class
                # A and an unlisted Class B, which the company facts leave out) counts every class, as the market value
                # does (R12-007: Legence's 107,976,000 Class A shares alone, a $5.6B value against $8.5B for both classes)
                rep = latest_filing(subs, ANNUAL_FORMS + ("10-Q",))
                got = self.filing_data(cik, rep) if rep else None
                p = of_every_class(p, (got or {}).get("cover_shares"))
            elif p.get("shares") and not filed_with and not p.get("no_cover_count"):
                p = self.newest_cover(cik, subs, p)
        except SourceError as e:
            if not e.busy:
                with self._build_lock:
                    self._built[str(cik)] = (time.time(), None, str(e))
            raise
        p["symbol"] = symbol.upper()
        p["deregistered"] = bool(_forms(subs) & DEREGISTERED)       # filed Form 15: no more reports follow (MS1-014)
        # five years of documents: a deep read can look that far back
        p["documents"] = sorted(documents(subs, days=5 * 366) + (documents(before[1], days=5 * 366) if before else []),
                                key=lambda d: d["at"], reverse=True)
        try:
            dep = self.ads(subs)
        except SourceError as e:
            if e.busy:
                raise
            dep = None
        if dep and dep.get("form") == "20-F" and dep.get("treasury"):
            # a 20-F cover page that counts the shares issued, treasury shares included: the market value counts the
            # shares outstanding (R8O-005 builder note: Eni's 3,146,765,114 held 189,083,769 in treasury)
            p = net_of_treasury(p, dep["treasury"])
        if dep and dep.get("ads"):
            known = ADS_RATIO_KNOWN.get(int(cik))
            p = with_ads(p, known or dep.get("ratio"))
            if known and dep.get("ratio") and abs(known - dep["ratio"]) > 1e-9:
                p["share_note"] = p["share_note"].replace(
                    "as its annual report states", f"as the depositary has set it (the annual report's cover page "
                    f"still gives the earlier figure, {dep['ratio']:,g})")
        elif dep and dep.get("unread"):
            p["ads_unread"] = True          # whether its US shares are depositary shares isn't known this time
        # a foreign company (a 20-F or 40-F filer, or depositary shares): its market value is checked against its own
        # profit before it is shown (stock_pages.cap_problem, R8V-001)
        p["foreign"] = bool(dep and (dep.get("form") in ("20-F", "40-F") or dep.get("ads"))) or (p.get("currency") or "USD") != "USD"
        # several classes of common stock (Berkshire, Visa, Alphabet): every class counted in the listed share's terms,
        # from the latest report's cover page, so the market value counts the whole company (R7V-001)
        common = [t for t in subs.get("tickers") or [] if not non_common(t)]
        if not p.get("ads_ratio") and (p.get("shares") is None or len(common) > 1):
            classes = self.classes(cik, subs)
            if classes:
                p["class_shares"] = classes
        with self._build_lock:
            if len(self._built) > 300:
                self._built.pop(next(iter(self._built)))
            # a build without the latest annual report (it couldn't be read just now) is kept a quarter of an hour, not
            # six, so the next look reads the report
            at = time.time() - (6 * 3600 - UNREAD_RETRY if p.get("annual_unread") or p.get("quarters_unread") or p.get("cover_unread") else 0)
            self._built[str(cik)] = (at, p)
        return for_symbol(p, symbol)


ANNUAL_FORMS = ("10-K", "20-F", "40-F")


def own_name(facts_json: dict | None, subs: dict | None) -> bool:
    """data100: whether the company facts are named for the company itself: their entityName is its name or one of its former names
    (legal forms and the SEC's state suffix aside). The SEC names a co-registrant's facts after the combined report's main registrant
    (NSTAR Electric's: "EVERSOURCE ENERGY"). No name in either: taken as its own."""
    from .theme_listed import name_key
    have = name_key((facts_json or {}).get("entityName"))
    own = {name_key((subs or {}).get("name"))} | {name_key(x.get("name")) for x in (subs or {}).get("formerNames") or [] if isinstance(x, dict)}
    own.discard("")
    return not have or not own or have in own


def proper(name) -> str:
    """A registrant's name as the SEC's capitals write it, in proper case ("EVERSOURCE ENERGY" -> "Eversource Energy"); a name already in
    mixed case as it is. R211: the one caser every US name goes through (stock_pages.proper_name)."""
    from ..stock_pages import proper_name
    return proper_name(" ".join(str(name or "").split())) or ""


UNREAD_RETRY = 15 * 60         # seconds a company built without its latest annual report (unreadable just then) is kept

# depositary-share ratios an annual report states wrongly, by the company's SEC number: ordinary shares per ADS.
# Mizuho (MFG): its 20-F cover page still says "American depositary shares, each of which represents two shares of
# common stock", the ratio from before its 1-for-10 share consolidation of 1 October 2020; since then one ADS has
# stood for 0.2 of a share (five ADSs to a share). Read as two, its market value was a tenth of its real one, $13.3B
# for about $130B, and its P/E 1.8 (R8V-001). The plausibility check in stock_pages.cap_problem catches any other case.
ADS_RATIO_KNOWN = {1335730: 0.2}


def latest_filing(subs: dict, forms: tuple) -> dict | None:
    """The newest filing of one of these forms in the filing list: {"form", "accn", "filed", "doc"}, or None."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    names = rec.get("form") or []
    docs = rec.get("primaryDocument") or [""] * len(names)
    best = None
    for form, acc, filed, doc in zip(names, rec.get("accessionNumber") or [], rec.get("filingDate") or [], docs):
        if form in forms and acc and (best is None or filed > best["filed"]):
            best = {"form": form, "accn": acc, "filed": filed, "doc": doc or ""}
    return best


QUARTER_READS = 3               # quarterly reports read from their own data files for one company (the three of a year)
QUARTER_DAYS = 420              # ...filed within this many days of the newest report


def missing_quarters(subs: dict | None, facts_json: dict | None) -> list[dict]:
    """The quarterly reports (10-Q) filed within QUARTER_DAYS of the newest one that the facts hold no figure of, newest first, at most
    QUARTER_READS: [{"form", "accn", "filed", "doc"}]."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    names = rec.get("form") or []
    docs = rec.get("primaryDocument") or [""] * len(names)
    rows = sorted(({"form": f, "accn": a, "filed": d, "doc": doc or ""}
                   for f, a, d, doc in zip(names, rec.get("accessionNumber") or [], rec.get("filingDate") or [], docs) if f == "10-Q" and a and d),
                  key=lambda x: x["filed"], reverse=True)
    if not rows:
        return []
    cut = (date.fromisoformat(rows[0]["filed"]) - timedelta(days=QUARTER_DAYS)).isoformat()
    rows = [r for r in rows if r["filed"] >= cut][:QUARTER_READS + 1]
    want = {r["accn"] for r in rows}
    facts = (facts_json or {}).get("facts") or {}
    for ns in ("us-gaap", "ifrs-full"):
        for body in (facts.get(ns) or {}).values():
            for figs in (body.get("units") or {}).values():
                if want:
                    want -= {f.get("accn") for f in figs if f.get("accn") in want}
    return [r for r in rows if r["accn"] in want][:QUARTER_READS]


def has_filing(facts_json: dict, accn: str) -> bool:
    """Whether the company facts hold the profit a filing reported for its year (the SEC adds a filing's figures to
    them some time after it is filed, and leaves some out). The profit, not the revenue: R10V-001, Deutsche Bank's
    20-F had its revenue in the facts (a note gives it plain) but its profit only for the consolidated entity, which
    the facts leave out, so the filing counted as read and its two newest years had no profit."""
    facts = (facts_json or {}).get("facts") or {}
    for ns in ("us-gaap", "ifrs-full"):
        for concept in NET_INCOME:
            for rows in (((facts.get(ns) or {}).get(concept) or {}).get("units") or {}).values():
                if any(r.get("accn") == accn and r.get("start") and 340 <= _days(r["start"], r["end"]) <= 380 for r in rows):
                    return True
    return False


def listings(subs: dict | None) -> dict[str, str]:
    """{ticker as quote screens write it: exchange} from the SEC's filing list, which gives the two side by side."""
    subs = subs or {}
    return {price_symbol(t): str(x).strip() for t, x in zip(subs.get("tickers") or [], subs.get("exchanges") or [])
            if t and x and str(x).strip()}


def for_symbol(p: dict, symbol: str) -> dict:
    """The company as one of its tickers sees it: with several classes of stock, the share count in that class's
    terms (BRK-B's in Class B shares, BRK-A's in Class A shares), so price times shares is the whole company's value;
    and the exchange that ticker is listed on (`listed_on`), when the SEC names it."""
    out = {**p, "symbol": symbol.upper()}
    on = (p.get("listings") or {}).get(price_symbol(symbol))
    if on:
        out["listed_on"] = on
    shares = (p.get("class_shares") or {}).get(price_symbol(symbol))
    if shares:
        out["shares"] = shares
    return out


def merge_facts(old: dict, new: dict) -> dict:
    """Two companies' facts as one (a predecessor's and its successor's): every concept's figures from both; where both
    give a period, the later filing wins as usual."""
    out = {**new, "facts": {}}
    for src in (old, new):
        for ns, concepts in (src.get("facts") or {}).items():
            into = out["facts"].setdefault(ns, {})
            for c, body in concepts.items():
                units = into.setdefault(c, {"units": {}})["units"]
                for u, rows in (body.get("units") or {}).items():
                    units[u] = list(units.get(u) or []) + list(rows)
    return out


def with_ads(p: dict, ratio: float | None) -> dict:
    """A company whose US shares are depositary shares: how many of its ordinary shares one ADS stands for (from the
    annual report), so market value, price to book and the like use the number of ADSs; and the note saying that the
    per-share figures in its accounts are per ordinary share."""
    p = dict(p)
    if ratio:
        p["ads_ratio"] = ratio
        words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 8: "eight", 10: "ten"}
        n = (words.get(ratio) or f"{ratio:,g}") if ratio >= 1 else f"1/{1 / ratio:g} of one"
        p["share_note"] = (f"The US-listed shares are American depositary shares (ADSs), each standing for {n} of the "
                           f"company's ordinary shares, as its annual report states. Earnings per share in its accounts "
                           f"are per ordinary share; market value, P/E and price to book use the number of ADSs.")
    else:
        p.pop("ads_ratio", None)
        p["share_note"] = ("The US-listed shares are American depositary shares (ADSs), and how many ordinary shares each "
                           "stands for couldn't be read from the annual report. Earnings per share in its accounts are "
                           "per ordinary share, and market value and price ratios count one ordinary share per ADS, so "
                           "they may be off by that ratio.")
    return p


def _latest(table: dict | None, label: str, skip_ttm: bool = False, last_only: bool = False):
    """The latest figure of a row; `last_only`: the latest year's or nothing (a balance from years ago isn't today's)."""
    rows = (table or {}).get("rows") or {}
    cols = (table or {}).get("cols") or []
    vals = rows.get(label) or []
    pairs = [(c, v) for c, v in zip(cols, vals) if not (skip_ttm and str(c).upper() == "TTM")]
    if last_only:
        return pairs[-1][1] if pairs else None
    pairs = [(c, v) for c, v in pairs if v is not None]
    return pairs[-1][1] if pairs else None


def usd_rate(p: dict) -> float | None:
    """US dollars to one unit of the currency the company reports in: 1 for dollars, today's rate for another
    currency when it was read (see with_fx), else None."""
    if (p.get("currency") or "USD") == "USD":
        return 1.0
    return (p.get("fx") or {}).get("rate")


def with_fx(p: dict, rate_of) -> dict:
    """A company reporting in another currency, with today's rate to US dollars (`rate_of(currency)`, dollars to one
    unit; it may fail) and the note that says what is in which currency. The figures themselves stay as reported:
    margins, growth and returns don't depend on the currency, and only ratios against the dollar price convert."""
    cur = p.get("currency") or "USD"
    if cur == "USD":
        return p
    p = dict(p)
    try:
        rate = float(rate_of(cur) or 0) or None
    except Exception:                      # no rate today: the reported figures still stand, price ratios don't
        rate = None
    name = p.get("currency_name") or cur
    note = (f"The company reports in {name} ({cur}): its figures here are in {cur} million, as filed. The share price "
            "is in US dollars, so market value, P/E, price to book and dividend yield convert the reported figures ")
    if rate:
        p["fx"] = {"rate": rate, "pair": f"{cur}/USD", "at": date.today().isoformat()}
        note += f"to dollars at today's rate ({_rate_text(cur, rate)})."
    else:
        p.pop("fx", None)
        note += "to dollars at today's rate, which couldn't be read just now, so they aren't shown."
    p["currency_note"] = note
    return p


def _rate_text(cur: str, rate: float) -> str:
    """"1 CAD = 0.7300 USD", or for a currency worth a cent or less "1 USD = 147.20 JPY"."""
    return f"1 {cur} = {rate:.4f} USD" if rate >= 0.01 else f"1 USD = {1 / rate:,.2f} {cur}"


def market_value(p: dict, price: float | None) -> float | None:
    """Price times shares, in $ million (ADSs counted as ADSs)."""
    shares = p.get("shares")
    if shares and p.get("ads_ratio"):
        shares = shares / p["ads_ratio"]
    return price * shares / M if price and shares else None


def split_since(p: dict, splits: list[dict] | None, today: str | None = None) -> dict:
    """`p` with its share count on the price's basis: a split or reverse split the price history lists after the day the count is
    dated (`shares_at`: a cover page's or balance sheet's day, or the annual report's filing day for a count its earnings per share
    imply) multiplies it by the split's ratio, said in `share_note`. The price is already on the new basis from the split's ex-date,
    while no filing gives the new count until the next report (lane dat57: Cytosorbents' 1:20 reverse split of 8 Sep 2026 beside
    62,842,748 shares on its 31 Jul cover put its value at $306 m against $15 m). `splits`: [{"date", "numerator", "denominator"}]."""
    at, shares = p.get("shares_at"), p.get("shares")
    if not at or not shares or not splits:
        return p
    if p.get("ads_ratio") or str(p.get("annual_form") or "").startswith(("20-F", "40-F")) or p.get("ads_unread"):
        # a foreign filer: its US price history's "split" is often a change in how many ordinary shares a depositary share stands for
        # (AstraZeneca's 1-for-2 of 2 Feb 2026, its ordinary shares listed in place of ADSs), which the depositary ratio already covers
        return p
    was = p.get("cover_was") if isinstance(p.get("cover_was"), dict) and p.get("shares_from") == "cover" else {}
    k, done = 1.0, []
    for s_ in sorted(splits, key=lambda s_: str(s_.get("date") or "")):
        d, n, m = str(s_.get("date") or "")[:10], s_.get("numerator"), s_.get("denominator")
        if d > at and (today is None or d <= today) and n and m and n > 0 and m > 0 and n != m:
            # round 38: a cover's day comes before the day its report is filed, and a report filed after a split may give the count on the new
            # basis already (GlobalTech's amended 10-Q of Oct 2026 gives 50,712,030 shares at 13 Aug where the first gave 152,136,091; its 1-for-3 was on
            # 27 Aug: put on today's basis once more, its market value was a third of the real one). Such a split is in the count: the
            # count moved by its ratio from the one before it
            if d <= str(was.get("filed") or "")[:10] and was.get("before") and abs(math.log(shares / was["before"] / (n / m))) <= BASIS_NEAR:
                continue
            k *= n / m
            done.append(f"{_fmt_ratio(n, m)} on {d}")
    if not done:
        return p
    out = {**p, "shares": round(shares * k), "shares_at": max(str(s_.get("date"))[:10] for s_ in splits if str(s_.get("date"))[:10] > at)}
    for key in ("class_shares",):
        if isinstance(p.get(key), dict):
            out[key] = {c: round(v * k) for c, v in p[key].items() if isinstance(v, (int, float))}
    note = (f"Shares: the {shares:,.0f} counted at {at} are put on today's basis for the split{'s' if len(done) > 1 else ''} since "
            f"({', '.join(done)}): {out['shares']:,.0f}.")
    out["share_note"] = (p["share_note"] + " " + note) if p.get("share_note") else note
    return out


def _fmt_ratio(n: float, m: float) -> str:
    f = lambda x: str(int(x)) if float(x).is_integer() else f"{x:g}"      # noqa: E731
    return f"{f(n)}-for-{f(m)}"


def pe_and_basis(p: dict, price: float | None, mcap: float | None = None) -> tuple[float | None, dict | None]:
    """(P/E, what its earnings cover) with one definition, the app's and the Indian pages' (R7V-002): the price over
    earnings per share for the last four reported quarters, from the filings. Without quarterly earnings per share,
    market value over the last four quarters' net profit; a company that reports only yearly (most foreign filers),
    the latest year's, said so: {"basis": "ttm" or "year", "end": the day those earnings run to}. A loss has no P/E.
    Earnings per share that don't agree with the market value over profit (several classes of stock, a share count
    read another way) give way to the market value over profit."""
    if not price:
        return None, None
    mcap = mcap if mcap is not None else market_value(p, price)
    fx = usd_rate(p)
    eps = p.get("eps") or {}
    per_share = (eps.get("value") * fx * (p.get("ads_ratio") or 1)) if eps.get("value") is not None and fx else None
    pl = p.get("pl") or {}
    has_ttm = bool(pl.get("cols")) and str(pl["cols"][-1]).upper() == "TTM"
    profit_ttm = _latest(pl, "Net Profit", last_only=True) if has_ttm else None
    profit_year = _latest(pl, "Net Profit", skip_ttm=True, last_only=True) if not has_ttm else _year_value(pl, "Net Profit")
    to_usd = lambda v: v * fx if v is not None and fx else None       # noqa: E731
    by_cap = lambda profit: (mcap / profit if mcap and profit and profit > 0 else None) if profit is not None else None  # noqa: E731
    ttm_end, year_end = p.get("ttm_end"), p.get("year_end")
    for basis, end, eps_ok, profit in (("ttm", ttm_end or eps.get("end"), eps.get("basis") == "ttm", to_usd(profit_ttm)),
                                       ("year", year_end, eps.get("basis") == "year", to_usd(profit_year))):
        if not eps_ok and profit is None:
            continue
        if eps_ok and per_share is not None:
            if per_share <= 0 or profit is not None and profit <= 0:
                return None, {"basis": basis, "end": eps.get("end") or end}
            pe = price / per_share
            cap_pe = by_cap(profit)
            if cap_pe is None or 0.67 <= pe / cap_pe <= 1.5:
                return pe, {"basis": basis, "end": eps.get("end") or end}
            return cap_pe, {"basis": basis, "end": end}
        if profit is not None:
            return by_cap(profit), {"basis": basis, "end": end}
    return None, None


def basis_profit(p: dict, basis: str | None) -> float | None:
    """The net profit a P/E's basis covers ("ttm": the last four quarters', "year": the latest year's), in US dollars
    million at today's rate; None without it or the rate."""
    pl = p.get("pl") or {}
    fx = usd_rate(p)
    has_ttm = bool(pl.get("cols")) and str(pl["cols"][-1]).upper() == "TTM"
    if basis == "ttm":
        v = _latest(pl, "Net Profit", last_only=True) if has_ttm else None
    elif basis == "year":
        v = _year_value(pl, "Net Profit") if has_ttm else _latest(pl, "Net Profit", skip_ttm=True, last_only=True)
    else:
        return None
    return round(v * fx, 2) if v is not None and fx else None


def _year_value(table: dict, label: str):
    """The latest full year's figure of a row, the trailing twelve months' column left out."""
    cols = [str(c).upper() for c in table.get("cols") or []]
    vals = (table.get("rows") or {}).get(label) or []
    years = [v for c, v in zip(cols, vals) if c != "TTM"]
    return years[-1] if years else None


def price_ratios(p: dict, price: float | None, high: float | None = None, low: float | None = None) -> dict:
    """`p` with its ratios at a price, and without the years its market value shows to be filed at the wrong scale (figure_scale.tables_checked): the
    one place a US company's price meets its figures, for its page, its deck and its Excel."""
    p = {**p, "ratios": ratios(p, price, high, low)}
    ok = figure_scale.tables_checked(p)
    if ok is p:
        return p
    gone, end = ok["scale_left_out"], str(p.get("year_end") or "")
    if end and _label(end) in gone:                 # the latest year is out: what is worked out on it is worked out on the year before it
        last = next((str(c) for c in reversed((ok.get("pl") or {}).get("cols") or []) if str(c).upper() != "TTM"), "")
        back = int(_label(end)[-4:]) - int(last[-4:]) if last[-4:].isdigit() else 0
        ok.update(year_end=f"{int(end[:4]) - back}{end[4:]}" if back > 0 else None, eps=None)
    ok["ratios"] = ratios(ok, price, high, low)
    return ok


def ratios(p: dict, price: float | None, high: float | None = None, low: float | None = None) -> dict:
    """The headline ratios the Indian pages state, worked out from the filings and the share price: market cap
    ($ million), P/E (see pe_and_basis), book value per share, ROE, ROCE and dividend yield.
    The share price is in dollars: a company reporting in another currency has its profit, book and dividends turned
    into dollars at today's rate for the ratios against the price; without the rate those ratios are left out."""
    shares = p.get("shares")
    if shares and p.get("ads_ratio"):        # depositary shares: the price is per ADS, so count ADSs
        shares = shares / p["ads_ratio"]
    mcap = price * shares / M if price and shares else None
    fx = usd_rate(p)
    usd = lambda v: v * fx if v is not None and fx else None    # noqa: E731
    # every input from the latest year's own column: a blank in that year is a blank ratio, never an older year's figure
    # beside this year's (R10V-001: Deutsche Bank's ROE took 2023's profit over 2025's equity)
    equity = _latest(p.get("balance"), "Equity", last_only=True)
    debt = _latest(p.get("balance"), "Borrowings", last_only=True)
    fy_profit = _latest(p.get("pl"), "Net Profit", skip_ttm=True, last_only=True)
    ebitda = _latest(p.get("pl"), "Operating Profit", skip_ttm=True, last_only=True)
    dep = _latest(p.get("pl"), "Depreciation", skip_ttm=True, last_only=True)
    divs = usd(_latest(p.get("cashflow"), "Dividends paid", last_only=True))
    # rel225 (NVDA's P/B 12.1 on the overview and 21.5 in the full analysis): the book value is the newest filed quarter's, on every page
    now = (p.get("balance_now") or {}).get("equity")
    book = usd(now if now is not None else equity)
    # rel225 (AAPL's ROE read 142.3%, 127.6% and 117.9% on three pages): the one return on equity, over the average of the two year-ends' equity
    from .screener import roe_by_year
    roe = next(reversed(list(roe_by_year(p).values()) or [None]))
    pe, _ = pe_and_basis(p, price, mcap)
    out = {"Current Price": price, "Market Cap": round(mcap, 1) if mcap else None,
           "Stock P/E": round(pe, 1) if pe else None,
           "Book Value": round(book * M / shares, 2) if book and shares else None,
           "ROE": round(roe, 1) if roe is not None else None,
           "ROCE": (round((ebitda - dep) / (equity + debt) * 100, 1)
                    if None not in (ebitda, dep, debt) and equity and equity + debt > 0 else None),
           "Dividend Yield": round(abs(divs) / mcap * 100, 2) if divs and mcap else 0.0 if mcap and fx else None}
    if high and low:
        out["High / Low"] = f"{high} / {low}"
    return {k: v for k, v in out.items() if v is not None}


# ---------- American depositary shares ----------
# A foreign company's shares often trade in the US as depositary shares (ADSs), each standing for a fixed number of its
# ordinary shares: five for TSMC, eight for Alibaba, half of one for some. Its filings count ordinary shares, so the
# market value from the ADS price needs that number, which the annual report states in words on its cover page
# ("American Depositary Shares, each representing eight Ordinary Shares") and again where it describes the ADSs.
_SMALL = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30, "forty": 40,
          "fifty": 50, "one hundred": 100, "hundred": 100, "one thousand": 1000}
_PARTS = {"half": 2, "third": 3, "quarter": 4, "fourth": 4, "fifth": 5, "tenth": 10, "twentieth": 20, "hundredth": 100}
_NUM = (r"\d[\d,]*(?:\.\d+)?\s*/\s*\d[\d,]*(?:th)?|\d[\d,]*(?:\.\d+)?|(?:one|a)[\s-]+(?:" + "|".join(_PARTS) + r")|"
        r"twenty[\s-]five|one\s+hundred|one\s+thousand|" + "|".join(sorted(_SMALL, key=len, reverse=True)))
ADS_RATIO = re.compile(
    r"(?:american\s+deposit[ao]ry\s+(?:shares?|receipts?)|\bADSs?|\bADRs?)\b[^.;]{0,100}?\b"
    r"represent(?:s|ing)\s+(?:an\s+ownership\s+interest\s+in\s+|the\s+right\s+to\s+receive\s+)?"
    r"(?P<n>" + _NUM + r")\s+(?:\(\s*[\d.,/]+\s*\)\s+)?(?:of\s+(?:one|an?)\s+)?(?P<rest>[^.;%]{0,60}?)\b(?:shares?|stock)\b", re.I)
# Release 234 (Arch Capital, "its market value doesn't agree with its own figures"): a cover page that lists depositary shares for a series of its
# preferred stock ("Depositary shares, each representing a 1/1,000th interest in a 5.45% Series F preferred share") says nothing of its common
# shares. American depositary shares of a preferred class are the listed share itself (Itaú), so those are left in.
PREFERRED_DS = re.compile(r"(?<!american )(?<!american\xa0)\bdeposit[ao]ry\s+shares?\b(?:(?!\bdeposit[ao]ry\b|\bAmerican\b|\bcommon\s+s|\bordinary\s+s)[^;]){0,260}?"
                          r"\bprefer(?:red|ence)\b(?:\s+(?:shares?|stock))?", re.I)
COVER = re.compile(r"pursuant\s+to\s+section\s+12\s*\(\s*b\s*\)", re.I)


def _number(t: str) -> float | None:
    t = re.sub(r"\s+", " ", t.strip().lower())
    m = re.fullmatch(r"([\d,.]+)\s*/\s*([\d,]+)(?:th)?", t)
    if m:
        a, b = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
        return a / b if b else None
    if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", t):
        return float(t.replace(",", ""))
    m = re.fullmatch(r"(?:one|a)[ -](\w+)", t)
    if m and m.group(1) in _PARTS:
        return 1 / _PARTS[m.group(1)]
    return _SMALL.get(t.replace(" ", "-") if t.startswith("twenty") else t)


def ads_ratios(text: str) -> list[float]:
    """Every "each ADS represents N shares" in a filing's text, in order: ordinary shares per depositary share."""
    out = []
    for m in ADS_RATIO.finditer(text):
        if re.search(r"\b(?:ADSs?|ADRs?|deposit[ao]ry|million|billion|thousand)\b", m.group("rest"), re.I):
            continue
        n = _number(m.group("n"))
        if n and 1e-4 <= n <= 1e7:
            out.append(n)
    return out


def ads_ratio(text: str) -> dict:
    """What an annual report says about depositary shares: {"ratio": ordinary shares per ADS, or None, "ads": whether
    its cover page lists depositary shares (or the listed shares are for them)}. The cover page's own figure wins;
    otherwise the figure the report states most often (a past ratio is in the past tense, so isn't read)."""
    cover = ""
    m = COVER.search(text)
    if m:                                     # the cover page: to the table of contents, with its footnotes
        cover = text[m.start(): m.start() + 8000]
        # the table of contents ends the cover, but only one after the list of registered securities: a page header
        # "Table of contents" link can sit above that list (Banco Santander-Chile's 20-F, R6V-001)
        listed = re.search(r"registered\s+pursuant\s+to\s+section\s+12\s*\(\s*b\s*\)\s+of\s+the\s+act", cover[200:], re.I)
        after = max(500, 200 + listed.end()) if listed else 500
        toc = re.search(r"table\s+of\s+contents", cover[after:], re.I)
        cover = cover[: after + toc.start()] if toc else cover
    cover = PREFERRED_DS.sub(" ", cover)
    ads = bool(re.search(r"deposit[ao]ry|\bADSs?\b|\bADRs?\b", cover, re.I))
    if not ads:
        return {"ratio": None, "ads": False}
    first = ads_ratios(cover)
    if first:
        return {"ratio": first[0], "ads": True}
    found = ads_ratios(text)
    if not found:
        return {"ratio": None, "ads": True}
    return {"ratio": max(dict.fromkeys(found), key=found.count), "ads": True}


# treasury shares at the balance sheet date, as an annual report states them in words: "A total of 189,083,769 of Eni's
# ordinary shares (203,137,967 at December 31, 2024) were held in treasury". Only a count said to be held in treasury:
# shares bought back or cancelled during the year, or held after a later cancellation, are other numbers
TREASURY_HELD = re.compile(
    r"(?P<n>\d{1,3}(?:,\d{3}){2,})\s+(?:of\s+[^.;()]{0,60}?\s+)?(?:[\w’']+\s+){0,3}?shares\s*(?:\([^)]{0,120}\)\s*)?"
    r"(?:were|are|was|is|being)?\s*(?:being\s+)?held\s+(?:in|as)\s+treasury", re.I)


def treasury_held(text: str) -> int | None:
    """The treasury shares an annual report says the company held (the first such statement), or None."""
    m = TREASURY_HELD.search(text or "")
    if not m:
        return None
    n = int(m.group("n").replace(",", ""))
    return n if n > 0 else None


def net_of_treasury(p: dict, treasury: float | None) -> dict:
    """A share count from a 20-F's cover page with the treasury shares taken out, when the cover page counted them:
    the count net of them sits closer to the year's average shares outstanding (which never includes them) than the
    cover page's own does. A count already net of treasury shares, or not from the cover page, is left as it is."""
    s, avg = p.get("shares"), p.get("avg_shares")
    if not s or not treasury or p.get("shares_from") != "cover" or treasury >= 0.5 * s:
        return p
    net = s - treasury
    if not avg or abs(net - avg) >= abs(s - avg):
        return p
    return {**p, "shares": float(net), "treasury_shares": float(treasury), "shares_from": "cover net of treasury"}


def filing_text(raw: str) -> str:
    """A filing's HTML as plain words, quickly (a 20-F runs to tens of megabytes): tags dropped, entities decoded,
    the inline XBRL header (thousands of context names) left out."""
    import html as _html
    raw = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", raw)
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", raw)))


# ---------- reading the filings themselves ----------
def html_text(html: str) -> str:
    """Plain text of an SEC HTML filing: inline XBRL tags, tables and styling flattened to readable lines."""
    from ..html_tree import tree
    with tree(html) as soup:
        for t in soup(["script", "style", "ix:header"]):
            t.decompose()
        text = soup.get_text("\n")
    text = re.sub(r"[ \t ]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


SECTIONS = {   # 10-K parts worth reading: (start heading, where the part ends)
    # sec151 (7 Dec, Enterprise Products: "ITEMS 1 AND 2. BUSINESS AND PROPERTIES", as many partnerships and energy companies head it,
    # read as no business part at all): Items 1 and 2 together are the business part too
    "business": (r"items?\s*1(?:\s*(?:and|&)\s*2)?\.?\s*(?:—|-|:)?\s*business\b", r"\n\s*item\s*1a\.?\s"),
    "risks": (r"item\s*1a\.?\s*(?:—|-|:)?\s*risk\s+factors", r"\n\s*item\s*(?:1b|1c|2)\.?\s"),
    "mdna": (r"item\s*7\.?\s*(?:—|-|:)?\s*management.s\s+discussion", r"\n\s*item\s*(?:7a|8)\.?\s"),
}


def section(text: str, start: str, end: str, cap: int = 60000) -> str:
    """One part of a 10-K. The table of contents names every part too, so of all the places the heading appears,
    the one followed by the longest stretch before the next part is the part itself."""
    best = ""
    for m in re.finditer(start, text, re.I):
        e = re.search(end, text[m.end():], re.I)
        chunk = text[m.start(): m.end() + (e.start() if e else cap)]
        if len(chunk) > len(best):
            best = chunk
    return best[:cap]


# ---------- what a company says it does, from its annual report (themes: a profile or encyclopedia line too thin to show the business) ----------
BUSINESS_BYTES = 6 * 1024 * 1024       # of an annual report read for the start of its business part: the part sits near the front
BUSINESS_FORMS = ("10-K", "10-KT", "20-F", "40-F")
BUSINESS_KEY = ("business", 7)         # sec151: 7, before "Items 1 and 2. Business and Properties" was read (Enterprise Products); e89: 6, before a contents page's "ITEM 1A:" (Skyworks, MACOM), a report out of the form's order (Intel, McDonald's) and "The Company is ..." / "The Company franchises ..." (Arm, McDonald's) were read; e85: 5, before a sentence of an operating company held as an LLC ("managing member of the OP") was passed over (_OP_LLC); lane n2: the reads kept before a 20-F's Item 4 was read (TSMC's and UMC's: nothing) are read again; r67e: 3, the openings kept before a sentence of how the company is held was passed over and a list of what it owns read; e78: 4, before a sentence of a REIT's tax status was passed over (REIT_TAX)
BUSINESS_PARTS = (     # (the part's heading at the start of a line, where it ends): a 10-K's Item 1 (SECTIONS), a 20-F's Item 4.B
    # e89 (Skyworks' and MACOM's 10-K contents pages print "ITEM 1A: RISK FACTORS.", a colon after the letter, so the contents page's Item 1
    # ran on past it and their cautionary notes were read as the opening): Item 1 ends at Item 1A however the number is followed
    (r"(?:^|\n)\s*" + SECTIONS["business"][0], r"\n\s*item\s*1a\b"),
    # lane n2 (the outside review of the live R33 decks: TSMC's and UMC's 20-F gave nothing, or a line on process technology): a 20-F's
    # whole Item 4, "Information on the Company", whose history part often says first what the company is (UMC: "We are one of the
    # world's largest independent semiconductor foundries") and whose business overview follows it...
    (r"(?:^|\n)\s*item\s*4\.?\s*(?:—|-|:)?\s*information\s+on\s+the\s+company\b", r"\n\s*item\s*(?:4\s*a|5)\b"),
    # ...else its business overview alone, the letter not always there ("Business Overview of the Company", TSMC), ending at the next
    # lettered part or at Item 4A/5
    (r"(?:^|\n)\s*(?:item\s*4\.?\s*)?(?:b\.?\s*)?business\s+overview\b(?:\s+of\s+the\s+company)?[ \t]*(?=\n)",
     r"\n\s*(?:(?:item\s*4\.?\s*)?c\.?\s*organi[sz]ational\s+structure|item\s*4\s*a\b|item\s*5\b)"),
    # e89 (Intel's and McDonald's 10-Ks, set out of the form's order with a cross-reference index at the back: no "Item 1. Business"
    # heading before the part, so nothing was read and both stayed on an encyclopedia's words): the report's own business heading
    # ("Overview", "Business Summary", "Description of the Business", "Business Overview") on a line of its own, its prose up to Item 1A
    (r"(?:^|\n)[ \t]*(?:overview|business\s+summary|description\s+of\s+(?:the\s+)?business|business\s+overview)[ \t]*(?=\n)",
     r"\n\s*(?:item\s*1a\b|risk\s+factors[ \t]*\n)"),
)
_BLOCK_END = re.compile(r"(?i)</(?:p|div|tr|td|th|li|h[1-6]|table|ul|ol)\s*>|<br\s*/?>")
# a line about the report itself, not the business
_REPORT_TALK = re.compile(r"forward[- ]looking|unless the context|unless otherwise (?:indicated|noted|stated)|references? (?:in this|to)\b|\brefers? to\b|"
                          r"\bannual report\b|\bform (?:10-k|20-f|40-f)\b|table of contents|trademarks?|incorporated (?:herein )?by reference|"
                          r"\bsee (?:note|item|part)\b|safe harbor|website|"
                          r"\b(?:was|were) (?:originally |first )?(?:incorporated|formed|founded|organi[sz]ed|established)\b|\bincorporated (?:in|as|under)\b|"
                          r"initial public offering|fiscal year|5[23]-week|"
                          # e85 (the R84 Software inputs read again: Shopify's opening "In addition, we operate in a highly competitive and
                          # rapidly changing environment. These statements are inherently uncertain and investors are cautioned ...", the end of
                          # its cautionary note; Clarivate's "... incorporated on January 7, 2019 under the laws of Jersey ... Our principal
                          # business offices are located at ...; our main telephone number is ..."): the cautionary note's own sentences and
                          # where the company is registered or reached are about the report or the company's papers, not its work
                          r"\bthese statements\b|\b(?:are|is) cautioned\b|\brapidly changing environment\b|\bincorporated on\b|"
                          r"\bprincipal (?:business|executive) offices?\b|\btelephone number\b|\bregistered office\b|\bforeign private issuer\b|"
                          r"\bemerging growth company\b|\bblank check\b", re.I)
# a sentence that says what the company is or does: the opening starts at the first one (a report can open with cautions and definitions)
_SAYS_WORK = re.compile(
    r"\b[Ww]e are (?:a|an|the|one of|primarily|principally|engaged)\b|"          # e85: "We" opening a sentence too (PayPal's "We operate ...")
    # e89 (Skyworks' "Skyworks Solutions, Inc., together with its consolidated subsidiaries (“Skyworks” or the “Company”), is a U.S.-based
    # global leader ...", a comma after the defined name; McDonald's "The Company franchises and owns and operates McDonald’s restaurants")
    # (Arm's 20-F: "The Company is a global leader in the semiconductor industry." before "In today’s technology-driven world,
    # semiconductors are the enablers of ...", a sentence of its industry, never of itself)
    r"(?:\b(?:[Cc]ompany|[Cc]orporation|[Gg]roup)|\)),? (?:is|are) (?:a|an|the|one of|primarily|principally|engaged)\b|"
    r"\b(?:incorporated|formed|founded|organi[sz]ed|established)\b[^.;]{0,80}? and (?:is|are) (?:primarily |principally |now )?(?:a|an|the|one of)\b|"
    r"^(?!(?:The|This|Our|These|It|Its|Such|Each|That|In|As|For|Since|If)\b)[A-Z][\w&.,’' -]{1,60}? (?:is|are) (?:a|an|one of|the)\b|"
    r"\b[Ww]e (?:\w+ly )?(?:design|develop|manufactur|produce|provide|offer|sell|operate|supply|make|deliver|own|serve)|"
    r"(?:\b(?:[Cc]ompany|[Cc]orporation)|\)),? (?:designs|develops|manufactures|produces|provides|offers|sells|operates|supplies|makes|delivers|"
    r"franchises|owns)\b|"
    # e85 (Shopify's 10-K opening, read again: "Shopify provides essential internet infrastructure for commerce.", passed over for the
    # cautionary note before it): the company's own name doing its work
    r"^(?!(?:The|This|Our|These|It|Its|Such|Each|That|We|In|As|For|Since|If)\b)[A-Z][\w&.’'-]{1,40}(?: [A-Z][\w&.’'-]{1,40}){0,3} "
    r"(?:designs|develops|manufactures|produces|provides|offers|sells|operates|supplies|makes|delivers|builds)\b")
# a sentence ends at a full stop before a capital, never at a legal form or an initial ("Qnity Electronics, Inc. is ...", "the U.S. market")
_SENTENCE_END = re.compile(r"(?<![A-Z]\.)(?<!\bInc\.)(?<!\bINC\.)(?<!\bCorp\.)(?<!\bLtd\.)(?<!\bCo\.)(?<!\bNo\.)(?<=[.!?])\s+(?=[A-Z“\"(])")


def report_lines(raw: str) -> str:
    """An annual report's HTML as plain words, one line a paragraph or table cell, quickly and without building a tree (filing_text keeps
    no lines; html_text builds the whole tree): the inline XBRL header, scripts and styles left out."""
    import html as _html
    raw = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", raw)
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = _BLOCK_END.sub("\n", re.sub(r"\s+", " ", raw))
    lines = (re.sub(r"[ \t\xa0]+", " ", x).strip() for x in _html.unescape(re.sub(r"<[^>]+>", "", raw)).split("\n"))
    return "\n".join(x for x in lines if x)


_FORMED_AND = re.compile(r"\b(?:was|were) (?:originally |first )?(?:incorporated|formed|founded|organi[sz]ed|established)\b[^.;]{0,80}? and "
                         r"(?=(?:is|are) (?:primarily |principally |now )?(?:a|an|the|one of)\b)", re.I)


def _prose(body: str, limit: int) -> list[str]:
    """The whole sentences of a part of a report, in order: sub-headings, page numbers, table cells and sentences about the report itself
    left out; about 4 x `limit` characters of them at most."""
    picks, lines = [], []
    for line in _listed(body.split("\n")):       # a paragraph set as one line a printed line (TSMC's 20-F) is one paragraph again
        if lines and len(lines[-1].split()) >= 8 and not lines[-1].rstrip().endswith((".", "!", "?", ":", "”", '"')) and line[:1].strip():
            lines[-1] += " " + line
        else:
            lines.append(line)
    for line in lines:
        if len(line.split()) < 12:               # a sub-heading, a page number, a table cell
            continue
        for x in _SENTENCE_END.split(line):
            x = x.strip()
            # e89 (Newmont's 10-K: "Newmont Corporation was incorporated in 1921 and is primarily a gold producer with significant
            # operations ...", passed over as a sentence of when it was formed, so its opening was "Doré is an alloy ..."): a sentence of
            # when the company was formed that goes on to say what it is stands, judged on that part
            talk = _REPORT_TALK.search(_FORMED_AND.sub(" ", x)) if _FORMED_AND.search(x) else _REPORT_TALK.search(x)
            if len(x.split()) >= 6 and x.endswith((".", "!", "?")) and not talk and not _STRUCTURE.search(x):
                picks.append(x)
        if sum(len(x) for x in picks) > 4 * limit:
            break
    return picks


# r67e (the owner's review of the live R65 REITs deck: Vornado moved out of "Office landlords" as its words say nothing of offices; its
# 10-K's Item 1 opens on three sentences of how it is held, "conducts its business through ... the Operating Partnership", "the sole general
# partner of ... the common limited partnership interest", and says what it owns only in a list: "We currently own all or portions of:" /
# "•19.2 million square feet of office space in 26 of the properties;"): a sentence of how the company is held or financed (its operating
# partnership, its general partner's interest, its cash flow owed to creditors first) says nothing of its work, and a list the opening
# introduces ("we own:", "consisting of:") is one sentence of its items
# e78 (the owner's review of the live R76 REITs deck: Essex Property Trust, "predominantly apartment communities", in "Other": its 10-K's
# opening, read to 700 characters, was its REIT tax election, "taxable REIT subsidiaries ... subject to federal income tax as a regular C
# Corporation ... consolidated by the Company for financial reporting purposes", and never reached the sentence of what it owns): a sentence of
# a company's tax status (its election to be taxed as a REIT, its taxable REIT subsidiaries) tells how it is held, not what it does
REIT_TAX = (r"\belect(?:ed|s)? to be (?:taxed|treated) as an? (?:reit|real estate investment trust)\b|\btaxable reit subsidiar(?:y|ies)\b|"
            r"\bqualif(?:y|ies|ied) (?:to be taxed )?as an? (?:reit|real estate investment trust)\b|\bfor federal income tax purposes\b|"
            r"\bconsolidated by the company for financial reporting purposes\b")
_REIT_TAX = re.compile(REIT_TAX, re.I)
# e85 (LIVE21A-009, the live R84 REITs log: Franklin BSP moved into "Mortgage REITs" because "The Company is the managing member of the OP and
# directly or indirectly held 91% of the common units ..."; LIVE21A-002: Welltower's stored words, its 10-K's three sentences "Welltower Inc.
# is the initial member and majority owner of Welltower OP ...", "... obligated to contribute as additional capital to Welltower OP", "All debt
# ... is incurred by Welltower OP ... fully and unconditionally guaranteed", none of its senior housing): an operating company held as an LLC
# (its managing or initial member, "the OP", its common units of membership interests, the equity it contributes to it, the debt the parent
# guarantees) tells how the company is held as an operating partnership does
_OP_LLC = (r"|\b(?:managing|initial|sole)\s+member\b|(?-i:\bOP\b)|\bcommon units of (?:membership|limited partnership) interests?\b|"
           r"\bcontribute\w* (?:it )?as additional capital\b|\bfully and unconditionally guarantee\w*\b")
_STRUCTURE = re.compile(r"\boperating partnership\b|\bgeneral partner\b|\blimited partnership (?:interest|units?)\b|\bumbrella partnership\b|"
                        r"\bupreit\b|\bability to pay dividends\b|\bobligations to (?:its |their )?creditors\b|\bdirect and indirect subsidiaries\b|"
                        + REIT_TAX + _OP_LLC, re.I)
_LIST_ITEM = re.compile(r"^\s*(?:[•●▪◦·‣∙○■□–—-]|\(?[a-z0-9ivx]{1,3}[.)])\s*")
LIST_CHARS = 420                        # of a list's items joined into the sentence that introduces them


def _listed(lines: list[str]) -> list[str]:
    """r67e: report lines with each list the prose introduces ("We currently own all or portions of:" and its bulleted items, a sub-heading
    of the list such as "New York:" passed over) joined into that one sentence, items by "; ", at most LIST_CHARS of them, ending in a full stop."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if line.rstrip().endswith(":") and len(line.split()) >= 4 and not _LIST_ITEM.match(line):
            items, j = [], i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if _LIST_ITEM.match(nxt):
                    items.append(_LIST_ITEM.sub("", nxt).rstrip(" ;,.").replace(" and", "", 1) if nxt.rstrip().endswith("; and") else
                                 _LIST_ITEM.sub("", nxt).rstrip(" ;,."))
                elif nxt.endswith(":") and len(nxt.split()) <= 5:
                    pass                                  # a heading inside the list ("New York:")
                else:
                    break
                j += 1
            if items:
                said, size = "", 0
                for x in items:
                    x = x.strip()
                    if not x.rstrip(":") or size + len(x) > LIST_CHARS:
                        break
                    # (an item that opens a list of its own, "51 properties consisting of:", runs on into its first item)
                    said += ("" if not said else " " if said.endswith(":") else "; ") + x
                    size += len(x) + 2
                said = said.rstrip(":").strip()
                if said:
                    out.append(f"{line.rstrip()} {said}.")
                    i = j
                    continue
        out.append(line)
        i += 1
    return out


def structure_only(text: str) -> bool:
    """r67e: whether a stored description's sentences all tell how the company is held or financed (_STRUCTURE), none what it does: the
    opening a 10-K reader kept before it passed over them (read again, theme_routes.thin_about)."""
    xs = [x for x in _SENTENCE_END.split(str(text or "").strip()) if len(x.split()) >= 4]
    return bool(xs) and all(_STRUCTURE.search(x) or not _SAYS_WORK.search(x) and not re.search(r"\b(?:own|operat|lease|sell|make|provid)\w*\b", x, re.I)
                            for x in xs) and any(_STRUCTURE.search(x) for x in xs)


def structure_opens(text: str) -> bool:
    """e85 (LIVE21A-009: Franklin BSP's stored words opening "Substantially all of the Company's business is conducted through FBRT OP LLC
    ... (the "OP")", then "The Company is the managing member of the OP ..."): whether a stored description's first sentence tells how the
    company is held (_STRUCTURE), the opening a reader kept before it passed such sentences over (read again, theme_routes.reader_due)."""
    xs = [x for x in _SENTENCE_END.split(str(text or "").strip()) if len(x.split()) >= 4]
    return bool(xs) and bool(_STRUCTURE.search(xs[0]))


def reit_tax_said(text: str) -> bool:
    """e78: whether a stored description holds a sentence of a REIT's tax status (REIT_TAX), which an opening read before e78 kept in place
    of what the company owns (read again, theme_routes.thin_about)."""
    return bool(_REIT_TAX.search(str(text or "")))


def business_opening(text: str, limit: int = 700) -> str:
    """What a company says it does at the start of its annual report's business part (a 10-K's "Item 1. Business", a 20-F's "Business
    overview"), from the report as lines (report_lines): the first paragraphs of prose after the heading, in the company's own words.
    Sub-headings ("Overview", "General"), sentences about the report itself (forward-looking statements, defined terms) and about when
    the company was formed are left out, and the opening starts at the first sentence that says what the company is or does; whole
    sentences only, `limit` characters at most. "" when the part isn't found (the contents page names it too: the part is the first
    heading followed by prose)."""
    fallback = None
    for start, end in BUSINESS_PARTS:
        body = ""
        for m in re.finditer(start, text, re.I):
            rest = text[m.end(): m.end() + 20000]
            # e89 (Newmont's "ITEM 1. BUSINESS (dollars in millions, except per share ... amounts)"): the heading's own note is no prose
            rest = re.sub(r"^[ \t]*\([^()\n]{0,200}\)", "", rest)
            e = re.search(end, rest, re.I)
            rest = rest[: e.start()] if e else rest
            if len(rest) > 1500:
                body = rest
                break
        if not body:
            continue
        picks = _prose(body, limit)
        first = next((i for i, x in enumerate(picks) if _SAYS_WORK.search(x)), None)
        if (start, end) == BUSINESS_PARTS[-1] and (first is None or first > 2):
            # e89: the report's own business heading is read only when it opens on what the company is or does (a heading of that name
            # in a contents page, a cross-reference index or a committee's report is no opening: BP's, Shell's, BHP's, GSK's 20-F)
            first = None
            continue
        if first is not None:
            break
        # lane n2: a part with no sentence that says what the company is or does (UMC's "Business Overview" opens on its fabs' quality)
        # gives way to the next part that has one; the first part found stands when none has
        fallback = fallback or picks
    else:
        picks, first = fallback or [], 0
    out, size = [], 0
    for x in picks[first:]:
        if size + len(x) + 1 > limit:
            break
        out.append(x)
        size += len(x) + 1
    return " ".join(out)


# ---------- a filing's own XBRL (the data the SEC's company facts are built from) ----------
# The SEC's company facts can leave a filing out: annual reports filed under the 2025 IFRS taxonomy (TSMC's and
# Ecopetrol's 20-F of April 2026) aren't in them at all, so their pages stopped at Dec 2024 (R7V-003). And they keep only
# figures without dimensions, so a company with several classes of shares (Berkshire, Visa) has no share count in them
# (R7V-001). Both come from the filing's own XBRL instance (<primary document>_htm.xml beside an inline XBRL filing).
_X_CTX = re.compile(r"<(?:[\w-]+:)?context\b[^>]*?\bid=\"([^\"]+)\"[^>]*>(.*?)</(?:[\w-]+:)?context\s*>", re.S)
_X_UNIT = re.compile(r"<(?:[\w-]+:)?unit\b[^>]*?\bid=\"([^\"]+)\"[^>]*>(.*?)</(?:[\w-]+:)?unit\s*>", re.S)
_X_MEASURE = re.compile(r"<(?:[\w-]+:)?measure\s*>\s*([^<\s]+)\s*<", re.S)
_X_DIVIDE = re.compile(r"<(?:[\w-]+:)?unitNumerator\s*>(.*?)</(?:[\w-]+:)?unitNumerator\s*>\s*<(?:[\w-]+:)?unitDenominator\s*>(.*?)"
                       r"</(?:[\w-]+:)?unitDenominator\s*>", re.S)
_X_MEMBER = re.compile(r"<(?:[\w-]+:)?explicitMember\b[^>]*?\bdimension=\"([^\"]+)\"[^>]*>\s*([^<\s]+)\s*<", re.S)
_X_TYPED = re.compile(r"<(?:[\w-]+:)?typedMember\b", re.S)
_X_DATE = {k: re.compile(rf"<(?:[\w-]+:)?{k}\s*>\s*([0-9-]{{10}})", re.S) for k in ("startDate", "endDate", "instant")}
_X_FACT = re.compile(r"<([\w-]+):([A-Za-z][\w.-]*)\b([^>]*?)(?:/>|>([^<]*)</\1:\2\s*>)", re.S)
_X_ATTR = re.compile(r"([\w:.-]+)\s*=\s*\"([^\"]*)\"")
_X_NS = re.compile(r"xmlns:([\w-]+)\s*=\s*\"([^\"]+)\"")
CLASS_AXIS = "StatementClassOfStockAxis"
EPS_CONCEPTS = ("EarningsPerShareBasic", "EarningsPerShareDiluted", "BasicEarningsLossPerShare", "DilutedEarningsLossPerShare")


def _x_namespace(uri: str) -> str | None:
    """The company facts' name for a taxonomy, from its address (any year's: the IFRS one moved to xbrl.ifrs.org in 2025)."""
    u = uri.lower()
    if "ifrs-full" in u:
        return "ifrs-full"
    if "fasb.org/us-gaap" in u:
        return "us-gaap"
    if "xbrl.sec.gov/dei" in u:
        return "dei"
    return None


def _x_unit(body: str) -> str | None:
    """"TWD", "shares" or "TWD/shares", as the company facts name units."""
    bare = lambda m: m.split(":")[-1]          # noqa: E731
    div = _X_DIVIDE.search(body)
    if div:
        num, den = _X_MEASURE.search(div.group(1)), _X_MEASURE.search(div.group(2))
        return f"{bare(num.group(1))}/{bare(den.group(1))}" if num and den else None
    m = _X_MEASURE.search(body)
    return bare(m.group(1)) if m else None


def instance(xml: str) -> dict:
    """A filing's XBRL instance read plainly: {"contexts": {id: {"start", "end", "dims": {axis: member}}}, "units":
    {id: unit}, "facts": [(namespace, concept, context id, unit or None, text)]} for the standard taxonomies (IFRS,
    US GAAP, the SEC's cover page). A document declaring entities is refused (nothing in an instance needs one)."""
    if re.search(r"<!(?:DOCTYPE|ENTITY)", xml[:5000], re.I):
        raise ValueError("an XBRL instance with a document type declaration")
    ns = {p: n for p, uri in _X_NS.findall(xml[:200000]) if (n := _x_namespace(uri))}
    contexts = {}
    for cid, body in _X_CTX.findall(xml):
        d = {k: (m.group(1) if (m := r.search(body)) else None) for k, r in _X_DATE.items()}
        dims = {a.split(":")[-1]: m.split(":")[-1] for a, m in _X_MEMBER.findall(body)}
        if _X_TYPED.search(body):
            dims["typed"] = "typed"
        contexts[cid] = {"start": d["startDate"], "end": d["endDate"] or d["instant"], "dims": dims}
    units = {uid: _x_unit(body) for uid, body in _X_UNIT.findall(xml)}
    facts = []
    for prefix, concept, attrs, text in _X_FACT.findall(xml):
        if prefix not in ns:
            continue
        a = dict(_X_ATTR.findall(attrs))
        if a.get("xsi:nil") == "true" or "contextRef" not in a:
            continue
        facts.append((ns[prefix], concept, a["contextRef"], units.get(a["unitRef"]) if a.get("unitRef") else None, (text or "").strip()))
    return {"contexts": contexts, "units": units, "facts": facts}


def _x_num(text: str) -> float | None:
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


# a filing may state its whole income statement for "the consolidated entity" as a dimension of its own, not as plain
# facts (R10V-001: Deutsche Bank's 20-Fs of 2025 and 2026 tag the statement under LegalEntityAxis =
# ConsolidatedBankEntityMember; the SEC's company facts leave such facts out, so its 2024 and 2025 profit was blank beside
# revenue, which a note also gives without it). That one dimension is the whole group, so its figures stand when the
# plain fact isn't given. A parent-only or segment dimension never does.
CONSOLIDATED_AXES = {"LegalEntityAxis", "ConsolidatedAndSeparateFinancialStatementsAxis", "ConsolidatedOrSeparateFinancialStatementsAxis"}


def consolidated_only(dims: dict) -> bool:
    """Whether a context's only dimension says "the consolidated entity" (ConsolidatedMember, ConsolidatedBankEntityMember...)."""
    if len(dims) != 1:
        return False
    axis, member = next(iter(dims.items()))
    return axis in CONSOLIDATED_AXES and bool(re.match(r"consolidated", member, re.I)) and not re.search(r"separate|parent", member, re.I)


ENTITY_AXIS = "LegalEntityAxis"


def registrants(inst: dict) -> dict:
    """data100 (the deck audits' Electric utilities: Connecticut Light & Power and NSTAR Electric showing Eversource's $13.5 bn revenue, its
    net profit and a $19.1 bn and $27.9 bn market value): who a report is filed for. A combined report (a utility holding company and the
    subsidiaries that file their own reports in it) gives its main registrant's figures without dimensions and each other registrant's
    under LegalEntityAxis, its cover's EntityCentralIndexKey naming each. {"main": the main registrant's SEC number or None, "members":
    {SEC number: its LegalEntityAxis member}, "names": {SEC number: its registrant name}, "symbols": {SEC number: [its cover's trading
    symbols]}}."""
    ctx = inst["contexts"]
    main, members, names, symbols, by_member = None, {}, {}, {}, {}
    for ns, concept, cid, unit, text in inst["facts"]:
        if ns != "dei" or concept != "EntityCentralIndexKey" or cid not in ctx:
            continue
        try:
            cik = int(str(text).strip())
        except ValueError:
            continue
        dims = ctx[cid]["dims"]
        if not dims:
            main = main or cik
        elif set(dims) == {ENTITY_AXIS}:
            members.setdefault(cik, dims[ENTITY_AXIS])
            by_member.setdefault(dims[ENTITY_AXIS], cik)
    titles = {cid: str(text) for ns, concept, cid, unit, text in inst["facts"] if ns == "dei" and concept == "Security12bTitle"}
    for ns, concept, cid, unit, text in inst["facts"]:
        if ns != "dei" or concept not in ("EntityRegistrantName", "TradingSymbol") or cid not in ctx or not str(text).strip():
            continue
        dims = ctx[cid]["dims"]
        who = main if ENTITY_AXIS not in dims else by_member.get(dims[ENTITY_AXIS])
        if who is None or (concept == "EntityRegistrantName" and set(dims) - {ENTITY_AXIS}):
            continue
        if concept == "EntityRegistrantName":
            names.setdefault(who, " ".join(str(text).split()))
        elif not non_common(price_symbol(str(text).strip())) and not NOT_ORDINARY.search(titles.get(cid, "")):
            # its common stock's symbols only: a preferred share or a note the cover lists (Pacific Gas and Electric's first preferred
            # stock in PG&E's report) is no listing of the shares the report counts
            symbols.setdefault(who, []).append(price_symbol(str(text).strip()))
    return {"main": main, "members": members, "names": names, "symbols": symbols}


def own_member(inst: dict, cik: int | None) -> tuple[str | None, dict]:
    """(the LegalEntityAxis member a report gives a registrant's own figures under, registrants(inst)) for a registrant filed in another
    company's combined report; (None, ...) when the report is its own (it is the main registrant, or the report names no registrant)."""
    reg = registrants(inst)
    if not cik or not reg["main"] or int(reg["main"]) == int(cik):
        return None, reg
    return reg["members"].get(int(cik)) or "", reg


def instance_facts(inst: dict, form: str, filed: str, accn: str, cik: int | None = None) -> dict:
    """A filing's figures without dimensions in the company facts' shape ({namespace: {concept: {"units": {unit:
    [rows]}}}}), so they merge with the SEC's own (see merge_facts). A figure given only for the consolidated entity
    (see consolidated_only) counts as the plain one, and the plain one wins where both are given.
    data100: read for `cik`, a registrant filed in another company's combined report (own_member): its own figures, those under its
    LegalEntityAxis member, are its plain ones, and the main registrant's are never its; {} when the report gives none of its own."""
    member, _ = own_member(inst, cik)
    if member == "":
        return {}
    out: dict = {}
    seen = set()
    for pass_ in (0, 1):                  # the plain facts first, then the consolidated entity's where they gave none
        for ns, concept, cid, unit, text in inst["facts"]:
            ctx = inst["contexts"].get(cid)
            val = _x_num(text) if unit else None
            if not ctx or val is None or not ctx["end"]:
                continue
            if member:
                if pass_ or ctx["dims"] != {ENTITY_AXIS: member}:
                    continue
            elif bool(ctx["dims"]) != bool(pass_) or (ctx["dims"] and not consolidated_only(ctx["dims"])):
                continue
            key = (ns, concept, unit, ctx["start"], ctx["end"])
            if key in seen:
                continue
            seen.add(key)
            row = {"end": ctx["end"], "val": val, "accn": accn, "form": form, "filed": filed}
            if ctx["start"]:
                row["start"] = ctx["start"]
            out.setdefault(ns, {}).setdefault(concept, {"units": {}})["units"].setdefault(unit, []).append(row)
    return out


NOT_ORDINARY = re.compile(r"prefer|debt|note|bond|warrant|unit|right|deposit|adr|ads|trust|capital|special_?(?:subordinate_?)?voting|dilut", re.I)


COUNT_MIN = 10_000              # fewer shares than this in a listed company's accounts are those of before its listing


def of_every_class(p: dict, cs: dict | None) -> dict:
    """`p`, whose share count is its accounts' own (an average of the year's, often with the options counted), with the one its newest report's cover page
    gives: every class together where it counts more than one (Release 262: also where that is the smaller, Newmark's 179.5 million shares for the 253.5 its
    diluted average counts with its partners' units). A count of one class is only taken where it isn't under the accounts', which may hold another. Two counts
    that can't be of the same shares (Ostin: 149.8 million on the cover, 2.3 million in its accounts) leave its market value out: shares_apart."""
    if not cs or cs.get("treasury") or cs.get("end", "") < (date.fromisoformat(p["year_end"]) - timedelta(days=400)).isoformat():
        return p
    ours, n = p.get("shares") or 0, cs["value"]
    if cs.get("twin") and ours and abs(n - cs["twin"] - ours) < 0.03 * ours < abs(n - ours):
        n -= cs["twin"]                   # two classes of the same number are one share's two votes (Petco's Class B-1 and B-2)
    ours = 0 if ours < COUNT_MIN else ours              # (Galaxy Digital's one share of before its listing)
    n = next((n / k for k in (1e3, 1e6) if ours and abs(n / k - ours) <= 0.1 * ours), n)          # typed in thousands of what it is (JBS: 1,071,859 million)
    alone = next((v for v in cs.get("each") or () if ours and abs(v - ours) <= 0.03 * ours), None)
    by_profit = p.get("profit_shares") or []
    if alone is not None and n > 1.1 * ours and p.get("outside_owners") is False and len(by_profit) > 1 and all(abs(v / alone - 1) <= 0.1 for v in by_profit):
        # one class is all its accounts count, no one else owns a part of the business, and year after year the profit over the earnings per share is that class
        # alone: the other class has votes and no share of the profit (DraftKings' 393 million Class B), never one that earns beside it (Richardson Electronics'
        # Class B). Where others do own a part (Carvana's holders of units), their class stands for it and counts
        if alone < n / 2:
            return {**p, "shares_apart": True, "shares_agree": False}          # (the larger class may be newer than the last year's accounts: not known)
        n = alone
    if cs.get("classes", 0) > 1 and ours and not 0.5 <= n / ours <= 10:          # (under a half: split back between the two, UTime's 4.97 and 0.50)
        return {**p, "shares_apart": True, "shares_agree": False}
    # (a smaller count of one class is taken where the same report's own average for the year bears it out: Ferrari's 177.3 million, 242.4 with its special
    # voting shares)
    same = bool(cs.get("avg")) and abs(n / cs["avg"] - 1) <= 0.03 < abs(ours / cs["avg"] - 1)
    if n < ours and cs.get("classes", 0) < 2 and not same or not cs.get("classes"):
        return p
    if p.get("shares_apart") and not ours:
        p = {k: v for k, v in p.items() if k != "shares_apart"}
    return {**p, "shares": n, "shares_from": "cover", "shares_at": cs.get("end") or p.get("shares_at")}


def cover_shares(inst: dict, cik: int | None = None) -> dict | None:
    """The shares outstanding a report's cover page gives for the company's own ordinary (common) shares, every class
    together, when the SEC's company facts leave them out because the cover page gives them per class or per kind of
    security (R10V-004: Baidu's Class A and Class B ordinary shares, BP's ordinary and preference shares): {"value",
    "end", "classes"}, at the latest date given. Preference shares, notes and depositary receipts are not counted.
    None without. data100: for `cik` filed in another company's combined report, its own count (under its LegalEntityAxis
    member), never the main registrant's."""
    ctx = inst["contexts"]
    entity, _ = own_member(inst, cik)
    if entity == "":
        return None
    by_end: dict[str, dict[str, float]] = {}
    for ns, concept, cid, unit, text in inst["facts"]:
        if concept != "EntityCommonStockSharesOutstanding" or unit != "shares" or cid not in ctx:
            continue
        dims = dict(ctx[cid]["dims"])
        if entity:
            if dims.pop(ENTITY_AXIS, None) != entity:
                continue
        elif ENTITY_AXIS in dims:
            continue
        member = next(iter(dims.values())) if dims else ""
        if len(dims) > 1 or member == "typed" or NOT_ORDINARY.search(member):
            continue
        v, end = _x_num(text), ctx[cid]["end"] or ""
        if v and v > 0 and end:
            by_end.setdefault(end, {}).setdefault(member, v)
    if not by_end:
        return None
    end = max(by_end)
    by, whole = {m: v for m, v in by_end[end].items() if m}, by_end[end].get("")
    if whole:          # a total beside its classes counts them already (111 Inc.: 175.7 million, of 103.7 and 72.0)
        by = {"": whole} if len(by) > 1 and whole >= 0.98 * sum(by.values()) else {"": whole, **by}
    # ...also where the total carries a name of its own (KE Holdings: 3,373 million ordinary shares, of 3,233 Class A and 140 Class B)
    total = next((m for m, v in by.items() if len(by) > 2 and abs(2 * v - sum(by.values())) <= 0.002 * v), None)
    if total is not None:
        by = {m: v for m, v in by.items() if m != total}
    out = {"value": float(sum(by.values())), "end": end, "classes": len(by), **({"each": sorted(by.values())} if len(by) > 1 else {})}
    twins = [v for v in by.values() if list(by.values()).count(v) > 1]
    if twins:
        out["twin"] = float(twins[0])
    # a cover page that counts the shares issued, its balance sheet giving those the company holds itself (Accenture: 671.3 million, 81.1 million of them its own)
    issued, held, out_ = {}, {}, {}
    for ns, concept, cid, unit, text in inst["facts"]:
        c = ctx.get(cid) or {}
        of = {"CommonStockSharesIssued": issued, "TreasuryStockCommonShares": held, "TreasuryStockShares": held, "CommonStockSharesOutstanding": out_}.get(concept)
        if of is not None and unit == "shares" and not entity and not c.get("start") and set(c.get("dims") or {}) <= {CLASS_AXIS} and (v := _x_num(text)) and v > 0:
            of.setdefault(c.get("end") or "", {}).setdefault(next(iter((c.get("dims") or {}).values()), ""), v)
    day = max(issued, default="")
    if day in held:
        a, b = (x[day][""] if "" in x[day] else sum(x[day].values()) for x in (issued, held))
        # (not where the balance sheet says as many are outstanding: Riskified's 148.2 million, its own 52.0 cancelled already)
        if b > 0.01 * a and sum(out_.get(day, {}).values()) < 0.99 * a and abs(out["value"] - a) < min(abs(out["value"] - (a - b)), 0.05 * a):
            out["value"] = float(out["value"] - b)
    # the treasury shares the accounts count at that date, and the year's average ordinary shares: a cover page that
    # counts the shares issued (BP's 16,486,312,994 ordinary shares at 31 Dec 2025, of which 1,109,588,000 were held in
    # treasury: R12-005, a market value of $127B against $119B) is taken net of them (net_of_treasury)
    for ns, concept, cid, unit, text in inst["facts"]:
        c = ctx.get(cid) or {}
        v = _x_num(text) if unit == "shares" else None
        if not v or v <= 0:
            continue
        if (concept == "NumberOfSharesOutstanding" and c.get("end") == end
                and c.get("dims") == {"ComponentsOfEquityAxis": "TreasurySharesMember"}):
            out.setdefault("treasury", v)
        elif (concept in ("WeightedAverageShares", "WeightedAverageNumberOfSharesOutstandingBasic") and c.get("end") == end
              and c.get("start") and _days(c["start"], end) > 300
              and (not c.get("dims") or c["dims"] == {"ClassesOfShareCapitalAxis": "OrdinarySharesMember"})):
            out.setdefault("avg", v)
    return out


def class_shares(inst: dict) -> dict[str, float]:
    """A company with several classes of common stock, from its report's cover page and earnings per share: {ticker:
    every class's shares counted in that ticker's class}, each class weighted by its earnings per share against the
    ticker's (a Berkshire Class A share earns what 1,500 Class B shares do; Alphabet's three classes earn alike).
    {} for a company with one class, or when a class's earnings per share isn't given (its weight can't be known)."""
    ctx = inst["contexts"]

    def cls(cid):
        # one class however the report names it: Berkshire's cover page says CommonClassAMember, its earnings per share
        # EquivalentClassAMember
        dims = (ctx.get(cid) or {}).get("dims") or {}
        m = dims.get(CLASS_AXIS) if len(dims) == 1 else None
        # (acc113: a plain "CommonStockMember" is a class of its own, "commonstock", not nothing)
        return (re.sub(r"member|equivalent|common|stock|shares?", "", m.lower()) or "ordinary") if m else None
    tickers: dict[str, str] = {}
    shares: dict[str, tuple[str, float]] = {}
    eps: dict[tuple, dict[str, float]] = {}
    plain_eps = False
    for ns, concept, cid, unit, text in inst["facts"]:
        member = cls(cid)
        if not member:
            # (acc113, LIVE20-004) one earnings-per-share figure for all classes, given with no class dimension: the classes share
            # the earnings alike (HEICO's common stock and Class A), whatever the weight of each class's EPS would have been
            if concept in EPS_CONCEPTS and unit and unit.endswith("/shares") and not (ctx.get(cid) or {}).get("dims") and (ctx.get(cid) or {}).get("start"):
                plain_eps = plain_eps or _x_num(text) is not None
            continue
        if concept == "TradingSymbol" and text:
            tickers.setdefault(price_symbol(text), member)
        elif concept == "EntityCommonStockSharesOutstanding" and unit == "shares":
            v, end = _x_num(text), ctx[cid]["end"] or ""
            if v and v > 0 and (member not in shares or end > shares[member][0]):
                shares[member] = (end, v)
        elif concept in EPS_CONCEPTS and unit and unit.endswith("/shares") and ctx[cid]["start"]:
            v = _x_num(text)
            if v is not None:
                eps.setdefault((ctx[cid]["start"], ctx[cid]["end"], concept), {}).setdefault(member, v)
    if len(shares) < 2 or not tickers:
        return {}
    # one period's earnings per share for every class: the latest, longest one that covers them all
    full = [(k, v) for k, v in eps.items() if set(shares) <= set(v) and all(v[m] for m in shares)]
    if not full and plain_eps and not eps:
        return {t: float(round(sum(n for _, n in shares.values()))) for t, member in tickers.items() if member in shares}
    if not full:
        return {}
    _, per = max(full, key=lambda kv: (kv[0][1], _days(kv[0][0], kv[0][1]), kv[0][2] == "EarningsPerShareBasic"))
    return {t: float(round(sum(n * per[m] / per[member] for m, (_, n) in shares.items())))
            for t, member in tickers.items() if member in shares}
