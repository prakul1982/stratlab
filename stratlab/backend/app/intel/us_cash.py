"""Release 262: a US filer's cash flow statement by year, out of its filings' structured facts: cash from operating, investing and financing, what it spends
on its own assets, and the dividends it pays. Checked against the statements 300 companies filed.

One rule for all: a year is read from the newest annual report that gives it, as that report states it, and never from a line an older one gave under
another name (General Electric's 2022: 1,371 of capital spending before its energy business left, 662 since). Nothing here reads anything: `facts` is the
company facts document sec.py has fetched."""
from __future__ import annotations

import re

OPERATING = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations", "CashFlowsFromUsedInOperatingActivities")
INVESTING = ("NetCashProvidedByUsedInInvestingActivities", "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations", "CashFlowsFromUsedInInvestingActivities")
FINANCING = ("NetCashProvidedByUsedInFinancingActivities", "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations", "CashFlowsFromUsedInFinancingActivities")
CHANGE = ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect",
          "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseExcludingExchangeRateEffect",
          "CashAndCashEquivalentsPeriodIncreaseDecrease")

# capital spending. WHOLE: a line that is all of it. OWN: a line for one kind of the company's own assets, added to the others printed beside it
# (EOG's wells 6,115 and its other property 479; Herc's rental fleet 1,097 and the rest 157). BOUGHT: assets bought from others, the whole only where a
# filer has no other line. SOFTWARE: the same
WHOLE = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
         "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "PurchaseOfPropertyPlantAndEquipment",
         "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets")
WELLS, WELLS_BOUGHT = "PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasPropertyAndEquipment"
OWN = ("PaymentsForCapitalImprovements", "PaymentsToAcquireOtherPropertyPlantAndEquipment", "PaymentsToDevelopRealEstateAssets", WELLS_BOUGHT, WELLS,
       "PaymentsToAcquireOilAndGasEquipment", "PaymentsToAcquireMiningAssets", "PaymentsToAcquireEquipmentOnLease", "PaymentsForFlightEquipment",
       "PaymentsToAcquireMachineryAndEquipment", "PaymentsForConstructionInProcess", "PaymentsToAcquireOtherProductiveAssets")
BOUGHT = ("PaymentsToAcquireAndDevelopRealEstate", "PaymentsToAcquireRealEstate", "PaymentsToAcquireOilAndGasProperty", "PaymentsToAcquireBuildings",
          "PaymentsToAcquireRealEstateHeldForInvestment", "PaymentsToAcquireTimberlands", "PurchaseOfInvestmentProperty")
SOFTWARE = ("PaymentsToDevelopSoftware", "PaymentsForSoftware")
CAPEX = WHOLE + OWN + BOUGHT + SOFTWARE
ONE_LINE = WHOLE[:2]           # the two names of the same line: a filer that changes one for the other has restated what it gives
LEASED, RENTED = "PaymentsToAcquireEquipmentOnLease", 3.0         # the machines a company leases out, and how many times its own plant they must be for it to live by them
PART = 0.5                     # a newer report's line under this share of an older one's, by another name, is a part of it

# dividends: what was paid, to the company's own shareholders first ("DividendsPaid" alone is the statement of changes in equity's: declared)
DIVIDENDS = ("DividendsPaidToEquityHoldersOfParentClassifiedAsFinancingActivities", "PaymentsOfDividends", "PaymentsOfDividendsCommonStock",
             "PaymentsOfOrdinaryDividends", "DividendsPaidClassifiedAsFinancingActivities", "DividendsPaid")


def totals(facts: dict, unit: str = "USD") -> tuple[dict, dict, dict]:
    """(cash from operating, from investing, from financing activities) by year end."""
    from . import sec
    out = []
    for names in (OPERATING, INVESTING, FINANCING):
        line = sec.flows(facts, names, "annual", unit)
        for e, reports in sec._yearly_filings(facts, names, unit, signed=True).items():
            line[e] = next(reports[0][c] for c in names if c in reports[0])
        out.append(line)
    _turned(facts, out, unit)
    return tuple(out)


def _turned(facts: dict, lines: list[dict], unit: str) -> None:
    """A total given with its sign turned over in the newest report (AMD's 2021: 686 and 1,895 received, both paid out in the two reports before): put right
    where the year's change in cash adds up only with the sign it had."""
    from . import sec
    change = sec.flows(facts, CHANGE, "annual", unit)
    before = [sec._yearly_filings(facts, names, unit, signed=True) for names in (OPERATING, INVESTING, FINANCING)]
    for e, moved in change.items():
        if not all(e in x for x in lines):
            continue
        now = [x[e] for x in lines]
        back = [-v if v and any(-v in r.values() for r in rs.get(e, [])[1:]) else v for v, rs in zip(now, before)]
        room = 0.01 * max(map(abs, now), default=0)
        if back != now and abs(sum(now) - moved) > room >= abs(sum(back) - moved):
            for x, v in zip(lines, back):
                x[e] = v


def _own_lines(x: dict[str, float], alone) -> list[str]:
    """The lines for one kind of its own assets in a report's year; `alone(name)`: whether a line is one of the cash flow statement itself, not a note's."""
    own = [c for c in OWN if c in x and alone(c)]
    if WELLS in own and x.get(WELLS_BOUGHT, 0) < x[WELLS]:
        own = [c for c in own if c != WELLS_BOUGHT]                    # beside the wells it drills: what it paid for others' (SM Energy's 34 of 1,472)
    return own


def in_parts(x: dict[str, float], alone) -> bool:
    """Whether the line that names all plant and equipment is for a part of it: a larger line beside it is for the aircraft it flies (SkyWest: 546 and 32) or the
    machines it rents out (Herc: 1,097 and 157). A maker that also leases what it makes (Deere: 2,868 and 1,360) spends the first on its customers."""
    whole = next((x[c] for c in WHOLE if c in x), None)
    return whole is not None and any(x[c] > (RENTED if c == LEASED else 1.0) * whole for c in _own_lines(x, alone))


def spent(x: dict[str, float], alone, parts: bool = False) -> float | None:
    """Capital spending out of one report's lines for a year. `parts`: the company's line for all plant and equipment is a part of it (in_parts)."""
    whole, own = next((c for c in WHOLE if c in x), None), _own_lines(x, alone)
    if whole and not (parts and own):
        return x[whole]
    if whole:                  # (a power plant bought beside the lines it builds, AEP's 3,453, is not one of them)
        return sum({x[c] for c in own}) + (x[whole] if whole != WHOLE[1] else 0.0)
    if own:                    # (the same figure under two of the names is one line: Diana Shipping's 3.7)
        return sum({x[c] for c in own})
    return next((x[c] for c in OWN + BOUGHT + SOFTWARE if c in x), None)


def capital_spending(facts: dict, unit: str = "USD") -> dict[str, float]:
    """{year end: what the company spent on its own assets}, as the newest annual report that gives the year states it."""
    from . import sec
    out = {e: abs(v) for e, v in sec.flows(facts, CAPEX, "annual", unit).items()}
    filed = sec._yearly_filings(facts, CAPEX, unit)
    alone = {e: (lambda c, e=e: sec._own_cash_line(facts, c, e, unit)) for e in filed}
    newest = sorted(e for e in filed if any(c in filed[e][0] for c in WHOLE))[-3:]
    parts = sum(in_parts(filed[e][0], alone[e]) for e in newest) * 2 > len(newest)          # one answer for all its years
    for e, reports in filed.items():
        got = [(spent(x, alone[e], parts), x) for x in reports]
        v, x = got[0]
        older = next(((w, y) for w, y in got[1:] if not set(x) & set(y) and w), None)
        if older and v < PART * older[0] and not (set(x) & set(ONE_LINE) and set(older[1]) & set(ONE_LINE)):
            v = older[0]
        out[e] = v
    return out


def dividends(facts: dict, unit: str = "USD") -> dict[str, float]:
    from . import sec
    return {e: abs(v) for e, v in sec.flows(facts, DIVIDENDS, "annual", unit).items()}


# the lines of an investing section by the names they are filed under, for whether they add up to its total
_LINE = re.compile(r"^(?:Payments|Proceeds|Purchase|CashAcquired|CashDivested)")
_NOT_INVESTING = re.compile(r"Debt|Stock|Dividend|NotesPayable|LinesOfCredit|Borrow|Lease|Warrant|Offering|Tax|Repurchase|Financing|Shares|Minority|Issuance|Capital(?!Impr)|"
                            r"Employee|Interest|Option|Partner|Members|Customer|Suppl|Operating|Restructuring|Legal|Mortgage(?!Back)|SecuredBy|BankOverdraft")
OPPOSITE = re.compile(r"^(?:Payments|Purchase)")


def explained(facts: dict, end: str, total: float, unit: str = "USD") -> bool:
    """Whether the investing lines filed under standard names come to the section's total, so that no line of the filer's own naming is missing from it."""
    from . import sec
    names = tuple(c for c in (facts.get("us-gaap") or {}) if _LINE.match(c) and not _NOT_INVESTING.search(c))
    reports = sec._yearly_filings(facts, names, unit, signed=True).get(end) if names else None
    if not reports:
        return False
    return abs(sum(-v if OPPOSITE.match(c) else v for c, v in reports[0].items()) - total) <= 0.005 * abs(total)


def nothing_spent(facts: dict, end: str, investing: float | None, depreciation: float | None, plant: float | None, unit: str = "USD") -> bool:
    """Whether a year without a line of capital spending is one in which nothing was spent, rather than one whose line has a name of the filer's own
    (ConocoPhillips's $12.6 bn, Cigna's, Valero's, Infosys's read as nil): no investing at all, or nothing owned to spend on, or every line of it known."""
    if not depreciation and (not plant or investing is None):
        return True
    return investing == 0 or investing is not None and explained(facts, end, investing, unit)
