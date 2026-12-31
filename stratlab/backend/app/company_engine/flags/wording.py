"""D: the words of "What most investors miss" (company plan 5.3 step 3, 9.2): every fact is a template filled with slots only (X3), and every
check carries its two plain readings, never one.

- TEMPLATES: template id -> (text with {slot}s, the slots' kinds, fired). The fixed words carry no digit (a number is always a slot, printed
  through its id so C1 reproduces it) and none of the banned words (gates/advice.BANNED and EXTRA here: no intent, no joining of checks
  into a story, no verdict). `fired` marks the facts that meet the check's own threshold (rules.json): a check stands out only through
  one of them (rules.stands_out).
- READINGS: a check id -> (one reading, another reading, where to look). Both readings are always printed together (Readings.one,
  Readings.other: the second ends with where the filings show more).
- Slot kinds: a figure (pct, pts, chg, whole, count, amt, x, num, kpi: the kpi's own kind, given in the slots as "kind"), a date (printed as
  its id's display), a label (a period label or a word from LABELS: ours, never a figure), labels (a list of period labels), quoted
  (another's words as they are: a filing's title, an agency, a rating symbol, a holder's name, the company's own sentence).

`spans(fact, ref_of)` turns a fact into the deck's spans (each figure a ref'd cell, each quoted slot marked as another's words);
`text(fact)` into one plain line (tests and Admin). `problems()` lists what is wrong with the table (a test runs it): a banned word, a
digit in the fixed words, a slot with no kind, a check with no readings."""
from __future__ import annotations

import re
from typing import Callable

FIGURE_KINDS = frozenset({"pct", "pts", "chg", "size", "whole", "count", "amt", "x", "num", "kpi"})
TEXT_KINDS = frozenset({"label", "labels", "quoted", "date", "role", "move", "opinion"})

# words a check never says (X3), beyond the advice line's banned words (S1): no intent, no story joining checks, no verdict (X8)
EXTRA = ("together these", "these suggest", "taken together", "this suggests", "deliberately", "deliberate", "concealed", "conceal",
         "hiding", "misleading", "mislead", "warning sign", "alarm", "alarming", "worrying", "dangerous", "score", "scored", "rank",
         "ranked", "verdict", "grade", "graded", "guilty", "wrongdoing", "illegal", "cheat", "cheated", "lied", "lying")

LABELS = {
    "role": {"CFO": "The chief financial officer", "CS": "The company secretary", "CEO/MD": "The chief executive or managing director",
             "independent director": "An independent director", "auditor": "The auditor", "officer": "An officer or director"},
    "move": {"resigned": "resigned", "appointed": "was appointed", "term_ended": "left at the end of the term", "left": "left"},
    "opinion": {"qualified": ", qualified", "adverse": ", adverse", "disclaimer": ", a disclaimer of opinion", "": ""},
}

T = {}


def _t(tid: str, text: str, kinds: dict[str, str], fired: bool = False) -> None:
    T[tid] = (text, kinds, fired)


# cash
_t("cfo_to_profit.low", "Cash from operations added up to {conv} of net profit over the {n} years to {end}.", {"conv": "pct", "n": "count", "end": "label"}, True)
_t("cfo_to_profit.cumulative", "Cash from operations added up to {conv} of net profit over the {n} years to {end}.", {"conv": "pct", "n": "count", "end": "label"})
_t("cfo_to_profit.amounts", "Cash from operations added up to {cfo} over the {n} years to {end}, against a net profit of {profit}, losses taken off.",
   {"cfo": "amt", "profit": "amt", "n": "count", "end": "label"})
_t("cfo_to_profit.negative", "Cash from operations was negative while net profit was positive in {k} of those years: {years}.",
   {"k": "count", "years": "labels"}, True)
_t("cfo_to_profit.longer", "Over the {n} years to {end} it was {conv}.", {"conv": "pct", "n": "count", "end": "label"})
# working capital
for _w, _n in (("receivable", "Receivable"), ("inventory", "Inventory")):
    _t(f"{_w}_days_vs_sales.rose", _n + " days rose from {from_days} to {to_days} between {start} and {end} while sales growth slowed from "
       "{g_start} to {g_end}.", {"from_days": "whole", "to_days": "whole", "start": "label", "end": "label", "g_start": "chg", "g_end": "chg"}, True)
    _t(f"{_w}_days_vs_sales.moved", _n + " days went from {from_days} to {to_days} between {start} and {end}; sales growth was {g_start} "
       "and then {g_end}.", {"from_days": "whole", "to_days": "whole", "start": "label", "end": "label", "g_start": "chg", "g_end": "chg"})
    _t(f"{_w}_days_rise.rose", _n + " days rose from {from_days} to {to_days} between {start} and {end}.",
       {"from_days": "whole", "to_days": "whole", "start": "label", "end": "label"}, True)
    _t(f"{_w}_days_rise.moved", _n + " days went from {from_days} to {to_days} between {start} and {end}.",
       {"from_days": "whole", "to_days": "whole", "start": "label", "end": "label"})
# related parties
_t("rpt_growth.grew", "Related-party transactions were {share} of sales in the half-year to {end}, and grew faster than sales in {k} of "
   "the last {n} half-years.", {"share": "pct", "end": "label", "k": "count", "n": "count"}, True)
_t("rpt_growth.high", "Related-party transactions were {share} of sales in the half-year to {end}.", {"share": "pct", "end": "label"}, True)
_t("rpt_growth.share", "Related-party transactions were {share} of sales in the half-year to {end}.", {"share": "pct", "end": "label"})
_t("rpt_loans.high", "Loans, guarantees and investments to related parties stood at {amount} at {end}, or {share} of net worth.",
   {"amount": "amt", "end": "label", "share": "pct"}, True)
_t("rpt_loans.extreme", "Loans, guarantees and investments to the promoter group stood at {amount} at {end}, or {share} of net worth, above "
   "the fixed level of {level}.", {"amount": "amt", "end": "label", "share": "pct", "level": "pct"}, True)
_t("rpt_loans.share", "Loans, guarantees and investments to related parties stood at {amount} at {end}, or {share} of net worth.",
   {"amount": "amt", "end": "label", "share": "pct"})
# pledge
_t("pledge.high", "Promoters had pledged {pct} of their shares at the end of {end}, against {before} four quarters before.",
   {"pct": "pct", "end": "label", "before": "pct"}, True)
_t("pledge.level", "Promoters had pledged {pct} of their shares at the end of {end}, against {before} four quarters before.",
   {"pct": "pct", "end": "label", "before": "pct"})
_t("pledge.high_one", "Promoters had pledged {pct} of their shares at the end of {end}.", {"pct": "pct", "end": "label"}, True)
_t("pledge.level_one", "Promoters had pledged {pct} of their shares at the end of {end}.", {"pct": "pct", "end": "label"})
# cdeck3b follow-up: the owner's fixed levels (rules.json "absolute"): above them a fact stands out with no family figure, said as such
_t("pledge.extreme", "Promoters had pledged {pct} of their shares at the end of {end}, above the fixed level of {level}; four quarters "
   "before it was {before}.", {"pct": "pct", "end": "label", "level": "pct", "before": "pct"}, True)
_t("pledge.extreme_one", "Promoters had pledged {pct} of their shares at the end of {end}, above the fixed level of {level}.",
   {"pct": "pct", "end": "label", "level": "pct"}, True)
_t("pledge.invoked", "A pledge of promoter shares was invoked, filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("pledge.invoked_trade", "Pledged shares of {who} were invoked on {date}.", {"who": "quoted", "date": "date"}, True)
_t("pledge.filed", "A pledge or encumbrance of promoter shares was filed on {date}: {title}.", {"date": "date", "title": "quoted"})
# promoter group
_t("promoter_selling.fell", "The promoters' stake went from {from_pct} in {start} to {to_pct} in {end}.",
   {"from_pct": "pct", "start": "label", "to_pct": "pct", "end": "label"}, True)
_t("promoter_selling.moved", "The promoters' stake went from {from_pct} in {start} to {to_pct} in {end}.",
   {"from_pct": "pct", "start": "label", "to_pct": "pct", "end": "label"})
_t("promoter_selling.sold", "The promoter group sold shares worth {value} on the market in the twelve months to {end}.",
   {"value": "amt", "end": "date"})
# dilution
_t("dilution.grew", "The share count grew {growth} a year over the {n} years to {end}.", {"growth": "chg", "n": "count", "end": "label"}, True)
_t("dilution.count", "The share count grew {growth} a year over the {n} years to {end}.", {"growth": "chg", "n": "count", "end": "label"})
_t("dilution.fewer", "The share count fell {growth} a year over the {n} years to {end}.", {"growth": "size", "n": "count", "end": "label"})
_t("dilution.preferential", "A preferential issue was filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("dilution.warrants", "Warrants were filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("dilution.qip", "A qualified institutional placement was filed on {date}: {title}.", {"date": "date", "title": "quoted"})
_t("dilution.rights", "A rights issue was filed on {date}: {title}.", {"date": "date", "title": "quoted"})
_t("dilution.fund_raise", "A fund raise was filed on {date}: {title}.", {"date": "date", "title": "quoted"})
# capex
_t("cwip_stuck.stuck", "Capital work in progress was {share} of fixed assets in {end}, and above a quarter of them in each of the {k} "
   "years to {end}.", {"share": "pct", "end": "label", "k": "count"}, True)
_t("cwip_stuck.share", "Capital work in progress was {share} of fixed assets in {end}.", {"share": "pct", "end": "label"})
# other income
_t("other_income_share.high", "Other income was above thirty per cent of profit before tax in {k} of the {n} years to {end}; over those "
   "years it was {share} of it.", {"k": "count", "n": "count", "end": "label", "share": "pct"}, True)
_t("other_income_share.share", "Other income was {share} of profit before tax over the {n} years to {end}.",
   {"share": "pct", "n": "count", "end": "label"})
# exceptional items
_t("exceptional_recurring.recurring", "Exceptional items were reported in {k} of the last {n} quarters to {end}: {quarters}.",
   {"k": "count", "n": "count", "end": "label", "quarters": "labels"}, True)
_t("exceptional_recurring.count", "Exceptional items were reported in {k} of the last {n} quarters to {end}.",
   {"k": "count", "n": "count", "end": "label"})
# the group against the listed company
_t("standalone_vs_consolidated.below", "Consolidated net profit was below the listed company's own in {k} of the {n} years to {end}; in "
   "{end} it was {cons} against {stand}.", {"k": "count", "n": "count", "end": "label", "cons": "amt", "stand": "amt"}, True)
_t("standalone_vs_consolidated.gap", "Consolidated net profit was {cons} in {end}, against {stand} for the listed company alone.",
   {"cons": "amt", "end": "label", "stand": "amt"})
# tax
_t("tax_rate.far", "The effective tax rate was below fifteen or above forty per cent in {k} of the {n} years to {end}; its median over "
   "those years was {median}.", {"k": "count", "n": "count", "end": "label", "median": "pct"}, True)
_t("tax_rate.median", "The effective tax rate's median over the {n} years to {end} was {median}.", {"n": "count", "end": "label", "median": "pct"})
# events
_t("auditor_change.filed", "An auditor's resignation or change was filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("auditor_change.resigned", "{role} resigned on {date}.", {"role": "role", "date": "date"}, True)
_t("auditor_change.modified", "The auditor's opinion on the results to {end} was modified{kind_words}, filed on {date}.",
   {"end": "label", "kind_words": "opinion", "date": "date"}, True)
_t("auditor_change.none", "No auditor's resignation or change was filed between {since} and {until}.", {"since": "date", "until": "date"})
_t("management_exits.exits", "{k} exits of officers or independent directors were filed between {since} and {until}.",
   {"k": "count", "since": "date", "until": "date"}, True)
_t("management_exits.few", "{k} exit of an officer or independent director was filed, on {date}.", {"k": "count", "date": "date"})
_t("management_exits.none", "No exit naming the chief financial officer, the company secretary, the chief executive or an independent "
   "director was filed between {since} and {until}.", {"since": "date", "until": "date"})
_t("management_exits.unnamed", "A resignation that names no role was filed on {date}: {title}.", {"date": "date", "title": "quoted"})
_t("management_exits.changed", "A change of a director or an officer (a departure, an election or an appointment) was filed on {date}: {title}.",
   {"date": "date", "title": "quoted"})
_t("management_exits.change", "{role} {move} on {date}.", {"role": "role", "move": "move", "date": "date"})
_t("management_exits.change_filed", "{role} {move} on {date}: {title}.", {"role": "role", "move": "move", "date": "date", "title": "quoted"})
_t("management_exits.filed", "Filed on {date}: {title}.", {"date": "date", "title": "quoted"})
_t("rating_action.downgrade", "{agency} downgraded the rating of {instrument} to {rating} on {date}.",
   {"agency": "quoted", "instrument": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.downgrade_any", "{agency} downgraded its rating of the company to {rating} on {date}.",
   {"agency": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.watch", "{agency} placed its rating of the company, {rating}, on watch or a negative outlook on {date}.",
   {"agency": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.not_cooperating", "{agency} said the company was not cooperating with it, on {date}.", {"agency": "quoted", "date": "date"}, True)
_t("rating_action.withdrawn", "{agency} withdrew its rating of the company on {date}.", {"agency": "quoted", "date": "date"}, True)
_t("rating_action.downgrade_from", "{agency} downgraded the rating of {instrument} from {previous} to {rating} on {date}.",
   {"agency": "quoted", "instrument": "quoted", "previous": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.downgrade_any_from", "{agency} downgraded its rating of the company from {previous} to {rating} on {date}.",
   {"agency": "quoted", "previous": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.downgrade_bare", "{agency} downgraded its rating of the company, filed on {date}.", {"agency": "quoted", "date": "date"}, True)
_t("rating_action.not_cooperating_rated", "{agency} rated the company {rating} and said it was not cooperating with it, on {date}.",
   {"agency": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.outlook", "{agency} kept its rating of the company at {rating} with a negative outlook, on {date}.",
   {"agency": "quoted", "rating": "quoted", "date": "date"}, True)
_t("rating_action.unread", "A rating filing on {date} names no action in what is stored: {title}.", {"date": "date", "title": "quoted"})
_t("rating_action.filed", "A rating downgrade was filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("rating_action.none", "No rating downgrade, watch or withdrawal was filed between {since} and {until}.", {"since": "date", "until": "date"})
_t("default.filed", "A delay or default in paying lenders was filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("default.insolvency", "Insolvency proceedings were filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("default.none", "No delay or default in paying lenders was filed between {since} and {until}.", {"since": "date", "until": "date"})
_t("regulator_action.filed", "A regulator's or tax authority's action was filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("regulator_action.none", "No regulator's or tax authority's action was filed between {since} and {until}.", {"since": "date", "until": "date"})
# the industry's own measures over time
_t("kpi.moved_far", "{name} went from {a} in {start} to {b} in {end}.", {"name": "label", "a": "kpi", "start": "label", "b": "kpi", "end": "label"}, True)
_t("kpi.moved", "{name} went from {a} in {start} to {b} in {end}.", {"name": "label", "a": "kpi", "start": "label", "b": "kpi", "end": "label"})
# concentration, as the company states it
_t("concentration.stated", "The company's own documents state: {quote}", {"quote": "quoted"}, True)
# positives
_t("rating_upgrade.upgrade", "{agency} upgraded its rating of the company to {rating} on {date}.", {"agency": "quoted", "rating": "quoted", "date": "date"}, True)
_t("debt_repaid.fell", "Borrowings fell from {from_amt} in {start} to {to_amt} in {end}.",
   {"from_amt": "amt", "start": "label", "to_amt": "amt", "end": "label"}, True)
_t("promoter_buying.bought", "The promoter group bought shares worth {bought} on the market in the twelve months to {end}, against {sold} "
   "sold.", {"bought": "amt", "end": "date", "sold": "amt"}, True)
_t("capacity_commissioned.filed", "Filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
_t("approvals.filed", "Filed on {date}: {title}.", {"date": "date", "title": "quoted"}, True)
# cdeck5b (phase 5, v2): the annual report's facts, read by AI with quote checks (flags/annual/extract.py); each names its page
_AR = {"end": "label", "page": "count", "quote": "quoted"}
_t("auditor_remarks.modified", "The auditor's report for the year to {end} (annual report, page {page}) states a modified opinion: {quote}", _AR, True)
_t("auditor_remarks.going_concern", "The auditor's report for the year to {end} (annual report, page {page}) states a material uncertainty "
   "about the company continuing as a going concern: {quote}", _AR, True)
_t("auditor_remarks.emphasis", "The auditor's report for the year to {end} (annual report, page {page}) draws attention to a matter: {quote}",
   _AR, True)
_t("auditor_remarks.caro_default", "The auditor's CARO report for the year to {end} (annual report, page {page}) states a default or delay "
   "in paying a lender: {quote}", _AR, True)
_t("auditor_remarks.caro_dues", "The auditor's CARO report for the year to {end} (annual report, page {page}) lists statutory dues of "
   "{amount} not deposited because of a dispute: {quote}", {**_AR, "amount": "amt"})
_t("auditor_remarks.caro_loans", "The auditor's CARO report for the year to {end} (annual report, page {page}) states loans, advances or "
   "guarantees given: {quote}", _AR)
_t("auditor_remarks.kam", "The auditor's report for the year to {end} (annual report, page {page}) names a key audit matter: {quote}", _AR)
_t("auditor_remarks.read", "The auditor's report for the year to {end} was read from page {page} of the annual report; no modified "
   "opinion, going-concern doubt, emphasis of matter or default was quoted from it.", {"end": "label", "page": "count"})
_t("contingent_liabilities.high", "Contingent liabilities stood at {amount} at {end}, or {share} of net worth (annual report, page {page}).",
   {"amount": "amt", "end": "label", "share": "pct", "page": "count"}, True)
_t("contingent_liabilities.share", "Contingent liabilities stood at {amount} at {end}, or {share} of net worth (annual report, page {page}).",
   {"amount": "amt", "end": "label", "share": "pct", "page": "count"})
_t("contingent_liabilities.amount", "Contingent liabilities stood at {amount} at {end} (annual report, page {page}).",
   {"amount": "amt", "end": "label", "page": "count"})
_t("contingent_liabilities.guarantees", "Guarantees given stood at {amount} at {end} (annual report, page {page}).",
   {"amount": "amt", "end": "label", "page": "count"})
_t("contingent_liabilities.dispute", "A claim of {amount} is listed among the contingent liabilities (annual report, page {page}): {quote}",
   {"amount": "amt", "page": "count", "quote": "quoted"})
_t("capitalised_costs.high", "Borrowing costs of {cap} were capitalised in the year to {end} (annual report, page {page}), against {exp} "
   "charged to profit: {share} of the year's borrowing costs.", {"cap": "amt", "end": "label", "page": "count", "exp": "amt", "share": "pct"}, True)
_t("capitalised_costs.share", "Borrowing costs of {cap} were capitalised in the year to {end} (annual report, page {page}), against {exp} "
   "charged to profit: {share} of the year's borrowing costs.", {"cap": "amt", "end": "label", "page": "count", "exp": "amt", "share": "pct"})
_t("capitalised_costs.amount", "Borrowing costs of {cap} were capitalised in the year to {end} (annual report, page {page}).",
   {"cap": "amt", "end": "label", "page": "count"})
_t("capitalised_costs.expensed", "Interest charged to profit was {exp} in {end}, as filed in the statements.", {"exp": "amt", "end": "label"})
_t("capitalised_costs.finance", "Finance costs charged to profit were {exp} in the year to {end} (annual report, page {page}).",
   {"exp": "amt", "end": "label", "page": "count"})
_t("cwip_stuck.aged", "Capital work in progress open for more than three years was {over} of {total} at {end}, or {share} (the ageing "
   "schedule in the annual report, page {page}).", {"over": "amt", "total": "amt", "end": "label", "share": "pct", "page": "count"}, True)
_t("cwip_stuck.ageing", "Capital work in progress open for more than three years was {over} of {total} at {end}, or {share} (the ageing "
   "schedule in the annual report, page {page}).", {"over": "amt", "total": "amt", "end": "label", "share": "pct", "page": "count"})
_t("concentration.annual", "The annual report for the year to {end} states, on page {page}: {quote}", _AR, True)
_t("concentration.annual_listed", "The annual report for the year to {end} states, on page {page}: {quote}", _AR)
TEMPLATES = T
ABSOLUTE = frozenset({"pledge.extreme", "pledge.extreme_one", "rpt_loans.extreme"})    # stand out above the owner's fixed level
ABSOLUTE_WORDS = "Above the fixed level set for this check; not a comparison with the industry."

KPI_RULES = ("gnpa_rise", "credit_cost_rise", "stage2_rise", "solvency_fall", "persistency_fall", "sbc_share_rise")

# a check id -> (one plain reading, another plain reading, where the filings show more): both always printed together (plan 9.2)
_KPI_R = ("This can mean the loans or policies written earlier are doing worse than when they were made.",
          "It can also mean a one-off or a change in how the measure is counted. The company's results presentation and the notes to its "
          "results explain the change.")
READINGS = {
    "cfo_to_profit": ("This can mean profit was booked before customers paid, or that cash went into stock and receivables as the business "
                      "grew.", "It can also mean the gap is a matter of timing that reverses in later years. The cash flow statement and the "
                      "notes on receivables in the annual report show where the cash went."),
    "receivable_days_vs_sales": ("This can mean customers were given longer to pay.", "It can also mean sales were booked before cash came "
                                 "in, or that the mix of customers changed. The annual report's ageing of receivables shows how old they are."),
    "inventory_days_vs_sales": ("This can mean stock was built ahead of demand that has not come yet.", "It can also mean a planned build "
                                "for a launch or a season, or dearer inputs held in stock. The annual report's inventory note shows what it is."),
    "receivable_days_rise": ("This can mean customers, often government or large clients, are paying more slowly.", "It can also mean "
                             "billing at the year's end or a change in the mix of contracts. The annual report's ageing of receivables "
                             "shows how old they are."),
    "inventory_days_rise": ("This can mean stock was built ahead of demand that has not come yet.", "It can also mean a planned build or "
                            "dearer inputs held in stock. The annual report's inventory note shows what it is."),
    "rpt_growth": ("This can mean more of the business runs through companies the promoters also own.", "It can also mean a group "
                   "structure where a sister company supplies or distributes at arm's length. The related-party note and the audit "
                   "committee's approvals show the terms."),
    "rpt_loans": ("This can mean the company's money is lent to or invested in entities of the promoter group.", "It can also mean "
                  "support for a subsidiary or a joint venture on stated terms. The related-party note shows the terms, the rate and "
                  "the repayment."),
    "pledge": ("This can mean the promoters borrowed against their shares, so a fall in the price can let lenders take the shares.",
               "It can also mean a routine loan for another business of the promoters, kept well covered. The shareholding pattern and "
               "the promoters' encumbrance filings show who lent and when."),
    "promoter_selling": ("This can mean the promoters are raising money or reducing their stake.", "It can also mean a sale to meet the "
                         "minimum public shareholding, a gift or a transfer within the family. The insider-trading and takeover "
                         "disclosures name each sale and its reason where one is given."),
    "dilution": ("This can mean each existing share owns a smaller part of the company.", "It can also mean new capital raised for growth "
                 "at the market price, or shares to employees. The allotment filings show who received the shares and at what price."),
    "cwip_stuck": ("This can mean projects are taking longer to finish than planned.", "It can also mean a large project that is still "
                   "on schedule. The annual report's schedule of capital work in progress, by age, shows how long each has been open."),
    "other_income_share": ("This can mean a large part of the profit comes from treasury income, interest or one-off gains rather than "
                           "the business itself.", "It can also mean a company holding cash for a planned use. The other income note "
                           "in the annual report shows what it is."),
    "exceptional_recurring": ("This can mean costs that recur are reported as exceptional, so the profit before them looks steadier.",
                              "It can also mean a run of genuine one-offs such as a restructuring. The notes to each quarter's results "
                              "say what each item was."),
    "standalone_vs_consolidated": ("This can mean subsidiaries are making losses that the listed company's own accounts do not show.",
                                   "It can also mean new businesses still being built inside subsidiaries. The consolidated accounts' "
                                   "segment and subsidiary notes show which ones."),
    "tax_rate": ("This can mean tax holidays, losses carried forward or disputes that may not last.", "It can also mean a lower rate "
                 "the law allows for its plants or exports. The tax note in the annual report reconciles the rate."),
    "auditor_change": ("This can mean a disagreement between the auditor and the company.", "It can also mean a routine change, such as "
                       "a group moving all its companies to one auditor. The auditor's resignation letter, filed with the exchange, "
                       "states the reason."),
    "management_exits": ("This can mean disagreements inside the company or a change in how it is run.", "It can also mean "
                         "retirements, the end of terms or moves within the group. Each exit filing states the reason the person gave."),
    "rating_action": ("This can mean the agency sees a weaker ability to pay lenders on time.", "It can also mean a cautious step after a "
                      "large borrowing for growth. The agency's rationale, published with the action, gives its reasons."),
    "default": ("This can mean the company could not pay a lender on the day the payment was due.", "It can also mean a delay that was "
                "cured within days, or a dispute over the terms. The company's filing and the lenders' notices give the details."),
    "regulator_action": ("This can mean a regulator found a problem with a plant, a product or a filing.", "It can also mean a routine "
                         "inspection with points that were later closed. The company's filing and the regulator's own notice give the details."),
    "auditor_remarks": ("This can mean the auditor saw a matter the reader of the accounts should weigh, such as a dispute, a default or a "
                        "doubt the accounts depend on.", "It can also mean a matter the auditor names every year for a business of this "
                        "kind, already explained in the notes. The auditor's report and the note it points to give the details."),
    "contingent_liabilities": ("This can mean claims, tax demands or guarantees that could become payable and would come out of net worth.",
                               "It can also mean disputes the company expects to win, or guarantees for its own subsidiaries' borrowing. "
                               "The annual report's note on contingent liabilities lists each claim and its stage."),
    "capitalised_costs": ("This can mean part of the interest is kept out of profit and added to the cost of assets being built.", "It can "
                          "also mean a large project funded by debt, where the accounting rules require it. The annual report's notes on "
                          "finance costs and capital work in progress show the projects."),
    "concentration": ("This can mean the revenue depends on one customer's orders or on the government's budget.", "It can also mean a "
                      "long contract with a steady customer. The company's documents and the annual report's segment note give the terms."),
    "rating_upgrade": ("This can mean the agency sees a stronger ability to pay lenders.", "It can also mean lower borrowing after an asset "
                       "sale or a fresh issue of shares. The agency's rationale gives its reasons."),
    "debt_repaid": ("This can mean cash from the business is paying down borrowings.", "It can also mean money from an asset sale or new "
                    "shares used to repay. The cash flow statement shows where the money came from."),
    "promoter_buying": ("This can mean the promoters are adding to their stake on the market.", "It can also mean a creeping acquisition "
                        "allowed each year, or warrants converted. The insider-trading disclosures name each purchase."),
    "capacity_commissioned": ("This can mean new capacity starts adding to sales.", "It can also mean a ramp-up that takes several quarters. "
                              "The company's filing and its next results say how much is running."),
    "approvals": ("This can mean a plant or a product can now be sold in a market it could not reach before.", "It can also mean an "
                  "approval that adds little revenue at first. The company's filing names what was approved."),
}
for _k in KPI_RULES:
    READINGS[_k] = _KPI_R

STANDING_WORDS = {"beyond_p90": "Beyond the family's top tenth", "below_p10": "Below the family's bottom tenth",
                  "above_median": "Above the family's median, within its range", "within_range": "Within the family's range",
                  "no_comparison": "No industry comparison"}
NO_COMPARISON_WHY = "fewer than eight companies of the family on the same basis"

_SLOT = re.compile(r"\{(\w+)\}")


def banned(text: str) -> list[str]:
    """The banned words a text says: the advice line's (S1) and this module's EXTRA (X3: no intent, no story, no verdict)."""
    from ..gates.advice import banned_in
    return banned_in(text) + [w for w in banned_in(text, EXTRA) if w not in banned_in(text)]


def parts(tid: str) -> list[tuple[str, str]]:
    """[("text", words) | ("slot", name)] of a template, in order."""
    text = TEMPLATES[tid][0]
    out, at = [], 0
    for m in _SLOT.finditer(text):
        if m.start() > at:
            out.append(("text", text[at:m.start()]))
        out.append(("slot", m.group(1)))
        at = m.end()
    if at < len(text):
        out.append(("text", text[at:]))
    return out


def kind_of(tid: str, slot: str, slots: dict | None = None) -> str:
    k = TEMPLATES[tid][1].get(slot, "")
    if k == "kpi":
        return str((slots or {}).get("kind") or "num")
    return k


def fired(tid: str) -> bool:
    return bool(TEMPLATES.get(tid, ("", {}, False))[2])


def label_text(kind: str, v) -> str:
    """A label slot's words: a period label as it is, a list of labels joined, a role or a move from LABELS."""
    if kind == "labels":
        xs = [str(x) for x in (v or [])]
        return ", ".join(xs[:-1]) + (" and " if len(xs) > 1 else "") + (xs[-1] if xs else "")
    if kind in ("role", "move", "opinion"):
        return LABELS[kind].get(str(v), str(v))
    return str(v or "")


def spans(tid: str, slots: dict, ref_of: Callable[[str], dict]) -> list[dict]:
    """The deck's spans of a filled template: fixed words as text, a figure or a date slot as its id's cell (ref_of(slot)), a label as
    words, a quoted slot as another's words. The first letter is upper case."""
    out: list[dict] = []
    for kind_, x in parts(tid):
        if kind_ == "text":
            out.append({"text": x})
            continue
        k = kind_of(tid, x, slots)
        if k in FIGURE_KINDS or k == "date":
            out.append(ref_of(x))
        elif k == "quoted":
            from ..words import uncut, whole_end          # sweep198: a stored cut ("... Limited, a…") is printed to its last whole clause (L1)
            if category_only(slots.get(x)):
                # deep206deck ("An independent director resigned on 19 Mar 2026: General."): a filing titled only by its category is no
                # reason or subject: the words and the colon before them are left off
                if out and set(out[-1]) == {"text"} and out[-1]["text"].rstrip().endswith(":"):
                    out[-1] = {"text": out[-1]["text"].rstrip()[:-1]}
                continue
            out.append({"text": whole_end(uncut(str(slots.get(x) or ""))), "outlet": "filing"})
        else:
            out.append({"text": label_text(k, slots.get(x))})
    merged: list[dict] = []
    for s in out:
        if merged and set(s) == {"text"} and set(merged[-1]) == {"text"}:
            merged[-1] = {"text": merged[-1]["text"] + s["text"]}
        else:
            merged.append(s)
    if merged and set(merged[0]) == {"text"}:
        merged[0] = {"text": merged[0]["text"][:1].upper() + merged[0]["text"][1:]}
    return merged


CATEGORY_ONLY = frozenset({"general", "updates", "general updates", "others", "other", "update", "intimation"})


def category_only(v) -> bool:
    """deep206deck: an exchange filing's title that is only its category ("General", "Updates"), which says nothing of what was filed."""
    return " ".join(str(v or "").split()).strip(" .:").lower() in CATEGORY_ONLY


def text(tid: str, slots: dict, show: Callable[[str, object], str] | None = None) -> str:
    """One plain line of a filled template (Admin, tests): figures shown by `show(kind, value)` (else as stored)."""
    out = []
    for kind_, x in parts(tid):
        if kind_ == "text":
            out.append(x)
            continue
        k = kind_of(tid, x, slots)
        v = slots.get(x)
        if k in FIGURE_KINDS or k == "date":
            out.append(show(k, v) if show else str(v))
        else:
            out.append(label_text(k, v))
    t = "".join(out)
    return t[:1].upper() + t[1:]


def missing_slots(tid: str, slots: dict) -> list[str]:
    """The slots a template names that the fact does not fill (X3)."""
    return [x for k, x in parts(tid) if k == "slot" and (slots.get(x) is None or (slots.get(x) == "" and TEMPLATES[tid][1].get(x) != "opinion")
                                                         or slots.get(x) == [])]


def problems() -> list[str]:
    """What is wrong with the templates and readings (tests/company_engine run it): a banned word, a digit in the fixed words, a slot with
    no kind or an unknown kind, a check of rules.json with no readings or no template."""
    out = []
    for tid, (t, kinds, _f) in TEMPLATES.items():
        fixed = _SLOT.sub("", t)
        if banned(fixed):
            out.append(f"{tid}: banned words {banned(fixed)}")
        if re.search(r"\d", fixed):
            out.append(f"{tid}: a digit in the fixed words")
        for x in _SLOT.findall(t):
            if x not in kinds:
                out.append(f"{tid}: slot {x} has no kind")
            elif kinds[x] not in FIGURE_KINDS | TEXT_KINDS:
                out.append(f"{tid}: slot {x} has an unknown kind {kinds[x]}")
    for rid, rd in READINGS.items():
        if len(rd) != 2 or not all(rd):
            out.append(f"{rid}: two readings needed")
        for r in rd:
            if banned(r):
                out.append(f"{rid}: banned words in a reading {banned(r)}")
            if re.search(r"\d", r):
                out.append(f"{rid}: a digit in a reading")
    for words in list(STANDING_WORDS.values()) + [NO_COMPARISON_WHY] + [v for d in LABELS.values() for v in d.values()]:
        if banned(words):
            out.append(f"label: banned words in '{words}'")
    from . import rules
    for r in rules.load()["rules"]:
        if r["id"] not in READINGS:
            out.append(f"{r['id']}: no readings")
        prefix = "kpi." if r["id"] in KPI_RULES else r["id"] + "."
        if not any(t.startswith(prefix) for t in TEMPLATES):
            out.append(f"{r['id']}: no template")
        for w in (r.get("name") or "", r.get("threshold_text") or ""):
            if banned(w):
                out.append(f"{r['id']}: banned words in '{w}'")
    return out
