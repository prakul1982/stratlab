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
    own = [c for c in OWN if c in x and (alone(c) or c == WELLS and WELLS_BOUGHT in x)]
    if WELLS in own:
        own = [c for c in own if c != WELLS_BOUGHT]                    # beside the wells it drills: what it paid for others' (SM Energy's 34 of 1,472; its 2,104 of 2024)
    return own


def in_parts(x: dict[str, float], alone) -> bool:
    """Whether the line that names all plant and equipment is for a part of it: a larger line beside it is for the aircraft it flies (SkyWest: 546 and 32) or the
    machines it rents out (Herc: 1,097 and 157). A maker that also leases what it makes (Deere: 2,868 and 1,360) spends the first on its customers."""
    whole = next((x[c] for c in WHOLE if c in x), None)
    return whole is not None and any(x[c] > (RENTED if c == LEASED else 1.0) * whole for c in _own_lines(x, alone))


def spent(x: dict[str, float], alone, parts: bool = False, adds_up=lambda: False) -> tuple[str, ...]:
    """The lines capital spending is the sum of in one report's year. `parts`: the company's line for all plant and equipment is a part of it (in_parts).
    `adds_up()`: whether the investing section comes to its total with every line in it (explained), so that none is a part of another."""
    whole, own = next((c for c in WHOLE if c in x), None), _own_lines(x, alone)
    if whole and not (parts and own):
        return (whole,)
    if whole:                  # (a power plant bought beside the lines it builds, AEP's 3,453, is not one of them)
        return (*own, *((whole,) if whole != WHOLE[1] else ()))
    if own:                    # (the same figure under two of the names is one line: Diana Shipping's 3.7)
        own = [c for i, c in enumerate(own) if x[c] not in [x[o] for o in own[:i]]]
        most = max((c for c in OWN if c in x and c != WELLS_BOUGHT), key=x.get, default=own[0])
        if x[most] <= sum(x[c] for c in own):
            return tuple(own)
        # (a larger line given by the year alone may hold the others, unless the section needs them all: Alliant Energy's 2,277 for its utility and 206 for the rest)
        return (most, *own) if adds_up() else (most,)
    names = OWN + BOUGHT + SOFTWARE if BOUGHT[0] not in x else BOUGHT + OWN + SOFTWARE
    return tuple(c for c in names if c in x)[:1]


def capital_spending(facts: dict, unit: str = "USD") -> dict[str, float]:
    """{year end: what the company spent on its own assets}, as the newest annual report that gives the year states it."""
    return _spending(facts, unit)[0]


def quarterly_spending(facts: dict, read) -> dict[str, float]:
    """The quarters' capital spending by the lines the newest year's is made of; `read`: a list of names -> {quarter end: value} (sec.reader)."""
    lines = _spending(facts, "USD")[1]
    if len(lines) < 2:
        return read(lines + tuple(c for c in CAPEX if c not in lines))
    each = [read((c,)) for c in lines]
    each[0] = each[0] or read(WHOLE)          # (a line its year alone names so: Alliant Energy's quarters have it as all its plant, 554 and 28)
    return {e: sum(abs(x.get(e, 0.0)) for x in each) for e in each[0] if all(e in x or not x for x in each)}


def _rather(older: tuple, newer: tuple, alone) -> bool:
    """Whether an older report's line for a year stays: the newest report no longer gives it, nor anything of its size (Asbury's 142.3 of capital spending, with
    only the property it bought left in the reports since). Not where the newest gives the same line under its other name."""
    (v, lines), (w, now) = older[:2], newer
    if set(now) & set(ONE_LINE) and set(lines) & set(ONE_LINE):
        return not alone(now[0]) and alone(lines[0]) and w < PART * v
    if set(now) <= set(BOUGHT + SOFTWARE):
        return not set(lines) <= set(BOUGHT + SOFTWARE)
    return w < PART * v and (alone(lines[0]) or not any(alone(c) for c in now))


def _spending(facts: dict, unit: str) -> tuple[dict[str, float], tuple[str, ...]]:
    """({year end: capital spending}, the lines the newest year's is the sum of)."""
    from . import sec
    out = {e: abs(v) for e, v in sec.flows(facts, CAPEX, "annual", unit).items()}
    filed = sec._yearly_filings(facts, CAPEX, unit)
    alone = {e: (lambda c, e=e: sec._own_cash_line(facts, c, e, unit)) for e in filed}
    newest = sorted(e for e in filed if any(c in filed[e][0] for c in WHOLE))[-3:]
    parts = sum(in_parts(filed[e][0], alone[e]) for e in newest) * 2 > len(newest)          # one answer for all its years
    lines: tuple[str, ...] = ()
    read: list[dict] = []

    def investing() -> dict[str, float]:
        if not read:
            read.append(totals(facts, unit)[1])
        return read[0]
    for e, reports in sorted(filed.items()):
        whole = lambda e=e: e in investing() and explained(facts, e, investing()[e], unit)          # noqa: E731
        got = [(sum(x[c] for c in cs), cs, x) for i, x in enumerate(reports) for cs in (spent(x, alone[e], parts, whole if not i else lambda: False),)]
        v, lines, x = got[0]
        older = next((g for g in got[1:] if g[0] and not set(g[1]) & set(x) and all(abs(x[c] - g[2][c]) <= 0.01 * abs(x[c]) for c in set(x) & set(g[2]))), None)
        if older and _rather(older, (v, lines), alone[e]):
            v, lines = older[:2]
        out[e] = v
    return out, lines


def dividends(facts: dict, unit: str = "USD") -> dict[str, float]:
    from . import sec
    return {e: abs(v) for e, v in sec.flows(facts, DIVIDENDS, "annual", unit).items()}


# the lines of an investing section by the names they are filed under, for whether they add up to its total
_LINE = re.compile(r"^(?:Payments|Proceeds|Purchase|CashAcquired|CashDivested)")
_NOT_INVESTING = re.compile(r"Debt|Stock|Dividend|NotesPayable|LinesOfCredit|Borrow|Lease|Warrant|Offering|Tax|Repurchase|Financing|Shares|Minority|Issuance|Capital(?!Impr)|"
                            r"Employee|(?<!Retained)Interest|Option|Partner|Members|Rent(?!al)|OtherEquity|Customer|Suppl|Operating|Restructuring|Legal|Mortgage(?!Back)|SecuredBy|BankOverdraft")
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
