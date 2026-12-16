"""cdeck5b (company plan 5.1 and 11, phase 5): a made-up annual report of cdeck3b's made-up hospital company (EXAMPLE, ₹ crore, years to
March), its pages as builder A's finder would locate them, and the AI's replies (fake: what a good read returns, and what a bad one does).

The pages are written the way Indian annual reports' text comes out of a PDF: a note's heading, its unit line, the year columns and one row a
line. Figures are scaled to the example company (net worth 610, interest 4, CWIP 30 in Mar 2026)."""
from __future__ import annotations

import json

DOC = {"title": "Annual Report 2025-26", "filed_at": "2026-07-28", "url": "https://nsearchives.nseindia.com/annual_reports/AR_EXAMPLE_2026.pdf"}

AUDITOR = """INDEPENDENT AUDITOR'S REPORT
To the Members of Example Hospitals Limited
Report on the Audit of the Consolidated Financial Statements
Opinion
We have audited the accompanying consolidated financial statements of Example Hospitals Limited (the Holding Company) and its subsidiaries.
In our opinion, the consolidated financial statements give a true and fair view in conformity with the Ind AS.
Emphasis of Matter
We draw attention to Note 48 to the consolidated financial statements, which describes the uncertainty relating to the outcome of the arbitration with the state government on the Raipur hospital project.
Our opinion is not modified in respect of this matter.
Key Audit Matters
Key audit matters are those matters that, in our professional judgment, were of most significance in our audit.
Revenue recognition for unbilled services at the year end
Impairment assessment of goodwill on the acquisition of Example Diagnostics"""

CARO = """Annexure A to the Independent Auditor's Report
(vii) (b) Details of statutory dues which have not been deposited on account of any dispute are given below: (₹ in crore)
Name of the statute Nature of dues Amount Period Forum
Income Tax Act, 1961 Income tax 18.25 AY 2019-20 CIT (Appeals)
Goods and Services Tax Act, 2017 GST 6.10 2018-19 Appellate Authority
(ix) (a) In our opinion, the Company has defaulted in the repayment of loans or borrowings to a lender: interest of ₹ 2.40 crore on a term loan from State Bank of India was paid 45 days late.
(iii) The Company has granted loans of ₹ 25.00 crore to a subsidiary during the year."""

CARO_CLEAN = """Annexure A to the Independent Auditor's Report
(vii) (b) There are no dues of income tax, goods and services tax or duty of customs which have not been deposited on account of any dispute.
(ix) (a) In our opinion, the Company has not defaulted in the repayment of loans or other borrowings or in the payment of interest thereon to any lender.
(iii) The Company has not granted any loans or provided any guarantee to companies, firms or other parties during the year."""

CONTINGENT = """Notes to the Consolidated Financial Statements for the year ended March 31, 2026
(All amounts in ₹ crore, unless otherwise stated)
38. Contingent liabilities and commitments
As at March 31, 2026 As at March 31, 2025
(a) Claims against the Group not acknowledged as debts
Income tax matters 120.40 110.20
Indirect tax matters 35.00 30.10
Other claims 30.00 28.00
(b) Guarantees given to banks on behalf of others 60.00 50.00
Total 245.40 218.30"""

CWIP = """Notes to the Consolidated Financial Statements for the year ended March 31, 2026
(All amounts in ₹ crore, unless otherwise stated)
4. Capital work-in-progress
CWIP ageing schedule as at March 31, 2026
CWIP Less than 1 year 1-2 years 2-3 years More than 3 years Total
Projects in progress 9.00 4.50 4.50 10.00 28.00
Projects temporarily suspended - - - 2.00 2.00
Total 9.00 4.50 4.50 12.00 30.00
CWIP ageing schedule as at March 31, 2025
CWIP Less than 1 year 1-2 years 2-3 years More than 3 years Total
Total 10.00 5.00 6.00 9.00 30.00"""

FINANCE = """Notes to the Consolidated Financial Statements for the year ended March 31, 2026
(All amounts in ₹ crore, unless otherwise stated)
29. Finance costs
Year ended March 31, 2026 Year ended March 31, 2025
Interest on borrowings 7.20 6.10
Less: Borrowing costs capitalised 3.20 2.10
Total finance costs 4.00 4.00"""

SEGMENTS = """Notes to the Consolidated Financial Statements for the year ended March 31, 2026
40. Segment information
The Group operates in one segment, healthcare services, in India.
Information about major customers
Revenue from one customer, a state government health scheme, amounted to 28.5% of the Group's revenue from operations for the year ended March 31, 2026 (previous year 22.0%)."""


def located(caro: str = CARO) -> dict:
    """The finder's located sections (builder A's shape is not known yet: {name: [(page, text)]}; extract.grouped also reads
    [{"page", "text"}])."""
    return {"auditor_report": [(101, AUDITOR)], "caro_annexure": [(106, caro)], "contingent_liabilities": [(180, CONTINGENT)],
            "cwip_ageing": [(150, CWIP)], "borrowing_costs_capitalised": [{"page": 160, "text": FINANCE}],
            "segment_information": [(200, SEGMENTS)], "related_parties": [(190, "Related party disclosures ...")]}


GOOD = {
    "auditor": {"items": [
        {"kind": "emphasis", "value": "", "unit": "", "page": 101, "quote": "We draw attention to Note 48 to the consolidated financial "
         "statements, which describes the uncertainty relating to the outcome of the arbitration with the state government on the Raipur "
         "hospital project."},
        {"kind": "kam", "value": "", "unit": "", "page": 101, "quote": "Revenue recognition for unbilled services at the year end"},
        {"kind": "kam", "value": "", "unit": "", "page": 101, "quote": "Impairment assessment of goodwill on the acquisition of Example Diagnostics"},
        {"kind": "caro_dues", "value": "18.25", "unit": "₹ in crore", "page": 106, "quote": "Income Tax Act, 1961 Income tax 18.25 AY 2019-20 CIT (Appeals)"},
        {"kind": "caro_default", "value": "2.40", "unit": "₹ crore", "page": 106, "quote": "In our opinion, the Company has defaulted in the "
         "repayment of loans or borrowings to a lender: interest of ₹ 2.40 crore on a term loan from State Bank of India was paid 45 days late."},
        {"kind": "caro_loans", "value": "25.00", "unit": "₹ crore", "page": 106, "quote": "The Company has granted loans of ₹ 25.00 crore to a subsidiary during the year."},
    ]},
    "contingent": {"items": [
        {"kind": "total", "value": "245.40", "unit": "₹ crore", "page": 180, "quote": "Total 245.40 218.30"},
        {"kind": "guarantees", "value": "60.00", "unit": "₹ crore", "page": 180, "quote": "(b) Guarantees given to banks on behalf of others 60.00 50.00"},
        {"kind": "dispute", "value": "120.40", "unit": "₹ crore", "page": 180, "quote": "Income tax matters 120.40 110.20"},
    ]},
    "capex": {"items": [
        {"kind": "cwip_total", "value": "30.00", "unit": "₹ crore", "page": 150, "quote": "Total 9.00 4.50 4.50 12.00 30.00"},
        {"kind": "cwip_over_3y", "value": "12.00", "unit": "₹ crore", "page": 150, "quote": "Total 9.00 4.50 4.50 12.00 30.00"},
        {"kind": "capitalised", "value": "3.20", "unit": "₹ crore", "page": 160, "quote": "Less: Borrowing costs capitalised 3.20 2.10"},
        {"kind": "finance_costs", "value": "4.00", "unit": "₹ crore", "page": 160, "quote": "Total finance costs 4.00 4.00"},
    ]},
    "concentration": {"items": [
        {"kind": "customer", "value": "28.5", "unit": "%", "page": 200, "quote": "Revenue from one customer, a state government health scheme, "
         "amounted to 28.5% of the Group's revenue from operations for the year ended March 31, 2026 (previous year 22.0%)."},
    ]},
}

GROUP_OF_TEXT = (("Key audit matters", "auditor"), ("Contingent liabilities", "contingent"), ("ageing", "capex"), ("Segment information", "concentration"))


def fake_ask(replies: dict | None = None, calls: list | None = None):
    """The AI, faked: the reply of the group whose pages it is sent (its PAGES), as JSON text; `calls` gets (system, text) of each call."""
    replies = GOOD if replies is None else replies

    def ask(system: str, text: str) -> str:
        if calls is not None:
            calls.append((system, text))
        g = next((g for w, g in GROUP_OF_TEXT if w in text), None)
        got = replies.get(g)
        if isinstance(got, Exception):
            raise got
        return got if isinstance(got, str) else json.dumps(got if got is not None else {"items": []})
    return ask


def report(replies: dict | None = None, caro: str = CARO):
    """The made-up report read through extract.read with the fake AI and an open budget: the AnnualReport."""
    from app.company_engine.flags.annual import extract as E
    rep, _held, _n = E.read(DOC, located(caro), fake_ask(replies), take_=lambda: True, symbol="EXAMPLE")
    return rep
