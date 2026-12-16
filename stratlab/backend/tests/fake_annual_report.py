"""cdeck5a: small fake Indian annual reports, page by page (each page a list of lines), for the annual report finder and batch
(app/company_engine/flags/annual). Made-up companies and figures; the wording follows the printed shape of an Indian annual report:
contents, board's report, the independent auditor's report on each basis with its CARO and internal financial controls annexures, the
statements and their notes.

- `troubled()`: Acme Infra Limited, FY ended 31 March 2026: a qualified opinion, a material uncertainty about going concern, an
  emphasis of matter, key audit matters, an other matter, CARO remarks (loans to a promoter-group company, disputed dues, a default), large
  contingent liabilities, an exceptional item, CWIP stuck for over 3 years, borrowing costs capitalised, one customer at 46% of revenue;
  a consolidated report with its own key audit matters and CARO clause (xxi).
- `clean()`: Beta Foods Limited: an unmodified opinion, key audit matters only, no exceptional items, no borrowing costs capitalised, no
  customer at 10%; standalone only (no subsidiaries), so its auditor's report names no basis.
- `pages_of(lines_pages)`: the pages as text (a running header and a page footer on each, as printed).
- `pdf(pages)`: a real PDF of the pages (reportlab), for the read through the pdf reader."""
from __future__ import annotations

HEADER = "{co} | Annual Report 2025-26"


def filler(n: int, about: str = "the year's operations") -> list[str]:
    words = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet")
    return [f"In the {words[n % 10]} {words[k % 10]} part {k} of page {n}, the report describes {about} in plain words." for k in range(24)]


def contents() -> list[str]:
    return ["Contents",
            "Corporate Information ........ 2",
            "Chairman's Message ........ 4",
            "Board's Report ........ 8",
            "Management Discussion and Analysis ........ 14",
            "Corporate Governance Report ........ 18",
            "Independent Auditor's Report on Standalone Financial Statements ........ 24",
            "Standalone Financial Statements ........ 34",
            "Key Audit Matters, Contingent liabilities, Related party disclosures ........ 40",
            "Independent Auditor's Report on Consolidated Financial Statements ........ 52",
            "Consolidated Financial Statements ........ 56",
            "Notice of the Annual General Meeting ........ 70"]


def board(co: str) -> list[list[str]]:
    return [
        ["Board's Report", "Dear Members,", f"Your Directors present the Annual Report of {co} for the year ended 31st March, 2026.",
         "Statutory Auditors",
         "The Independent Auditors' Report to the members for the year under review contains an emphasis of matter, which is",
         "self-explanatory and does not call for any further comments.",
         "Related party transactions",
         "All related party transactions entered into during the year were on an arm's length basis and in the ordinary course.",
         "Contingent liabilities of the Company are described in the notes to the financial statements."] + filler(1, "the board's report"),
        ["Management Discussion and Analysis", "Segment information: the Company's business is reviewed in two segments.",
         "Our largest customer, a state utility, is served under long-term contracts."] + filler(2, "the industry"),
    ]


def auditor_standalone(co: str) -> list[list[str]]:
    return [
        ["INDEPENDENT AUDITOR'S REPORT",
         f"To the Members of {co}",
         "Report on the Audit of the Standalone Financial Statements",
         "Qualified Opinion",
         f"We have audited the accompanying standalone financial statements of {co} (\"the Company\"), which comprise the",
         "Balance Sheet as at 31st March, 2026, and the Statement of Profit and Loss for the year ended 31st March, 2026.",
         "In our opinion, except for the effects of the matter described in the Basis for Qualified Opinion section,",
         "Basis for Qualified Opinion",
         "The Company has not recognised interest of Rs 42.10 crore on its overdue loans from banks for the year ended",
         "31st March, 2026. Had the interest been recognised, the loss for the year would have been higher by Rs 42.10 crore.",
         "Material Uncertainty Related to Going Concern",
         "We draw attention to Note 41 which indicates that the Company's current liabilities exceeded its current assets",
         "by Rs 310.55 crore as at 31st March, 2026. Our opinion is not modified in respect of this matter.",
         "Emphasis of Matter",
         "We draw attention to Note 38(b) regarding a demand of Rs 128.40 crore from the tax authorities, which the Company has",
         "contested. Our opinion is not modified in respect of this matter."],
        ["Key Audit Matters",
         "Key audit matters are those matters that, in our professional judgment, were of most significance in our audit.",
         "1. Recoverability of trade receivables from a state utility of Rs 640.20 crore",
         "Refer Note 12. The receivables are overdue for more than 365 days. Our procedures included confirmations.",
         "2. Carrying value of capital work-in-progress of Rs 905.00 crore",
         "Refer Note 5. Several projects have been in progress for more than three years.",
         "Information Other than the Standalone Financial Statements and Auditor's Report Thereon",
         "The Company's Board of Directors is responsible for the other information."],
        ["Management's Responsibility for the Standalone Financial Statements",
         "The Company's Board of Directors is responsible for the matters stated in section 134(5) of the Act.",
         "Other Matter",
         "The financial statements of the Company for the year ended 31st March, 2025 were audited by the predecessor auditor,",
         "who expressed a modified opinion on those statements on 28th May, 2025.",
         "Report on Other Legal and Regulatory Requirements",
         "1. As required by the Companies (Auditor's Report) Order, 2020 (\"the Order\"), we give in \"Annexure A\" a statement",
         "on the matters specified in paragraphs 3 and 4 of the Order.",
         "2. (f) With respect to the adequacy of the internal financial controls, refer to our separate Report in \"Annexure B\"."],
        ["Annexure A to the Independent Auditor's Report",
         "(Referred to in paragraph 1 under 'Report on Other Legal and Regulatory Requirements' section of our report of even date)",
         "(i) (a) The Company has maintained proper records showing full particulars of Property, Plant and Equipment.",
         "(ii) The inventory has been physically verified by the management during the year.",
         "(iii) During the year the Company has granted unsecured loans of Rs 85.00 crore to Acme Holdings Private Limited, a",
         "company in the promoter group. The loans are repayable on demand and no repayment has been demanded.",
         "(iv) In our opinion, the Company has complied with sections 185 and 186 of the Act."],
        ["Annexure A to the Independent Auditor's Report",
         "(vii) (a) The Company has not been regular in depositing undisputed statutory dues including Goods and Services Tax",
         "and provident fund. (b) Statutory dues not deposited on account of disputes are as follows:",
         "Name of the statute Nature of dues Amount (Rs crore) Forum where dispute is pending",
         "Income-tax Act, 1961 Income tax 128.40 Commissioner of Income Tax (Appeals)",
         "(ix) (a) The Company has defaulted in the repayment of loans and borrowings to banks of Rs 210.00 crore, outstanding",
         "for up to 180 days as at the balance sheet date.",
         "(xxi) Not applicable to standalone financial statements."],
        ["Annexure B to the Independent Auditors' Report",
         "Report on the Internal Financial Controls with reference to the standalone financial statements under Clause (i) of",
         "Sub-section 3 of Section 143 of the Companies Act, 2013",
         "We have audited the internal financial controls with reference to financial statements of the Company."],
    ]


def statements_standalone(co: str) -> list[list[str]]:
    return [
        ["Standalone Balance Sheet as at 31st March, 2026", "(Rs in crore)", "Assets", "Property, plant and equipment 5 1,820.40 1,790.10",
         "Capital work-in-progress 5 905.00 880.25", "Income tax assets (net) 112.30 98.70", "Total assets 4,210.55 4,005.30",
         "Contingent liabilities and commitments (refer note 38)"],
        ["Standalone Statement of Profit and Loss for the year ended 31st March, 2026", "Revenue from operations 22 2,410.75 2,655.10",
         "Total income 2,498.10 2,731.45", "Profit before exceptional items and tax (88.20) 120.45",
         "Exceptional items (refer note 34) (64.00) -", "Loss for the year (152.20) 85.30"],
        ["1. Material accounting policies",
         "Provisions, contingent liabilities and contingent assets",
         "A contingent liability is a possible obligation that arises from past events and is disclosed in the notes.",
         "Contingent liabilities are not recognised in the financial statements.",
         "Borrowing costs",
         "Borrowing costs directly attributable to the acquisition of qualifying assets are capitalised as part of the cost.",
         "Operating segments",
         "Operating segments are reported in a manner consistent with the internal reporting to the chief operating decision maker.",
         "Exceptional items",
         "Items of income or expense of such size, nature or incidence are disclosed separately as exceptional items."],
        ["5. Property, plant and equipment and capital work-in-progress",
         "(a) Capital work-in-progress (CWIP) ageing schedule",
         "CWIP Less than 1 year 1-2 years 2-3 years More than 3 years Total",
         "Projects in progress 40.10 35.60 60.30 769.00 905.00",
         "Projects temporarily suspended - - - - -",
         "(b) Borrowing costs capitalised during the year amounted to Rs 36.75 crore (previous year Rs 31.20 crore). The",
         "capitalisation rate used was 9.10% (previous year 8.85%), the weighted average rate of the Company's borrowings."],
        ["34. Exceptional items",
         "Exceptional items represent an impairment of Rs 64.00 crore on the Company's investment in Acme Solar Private Limited,",
         "a subsidiary, following the cancellation of its power purchase agreement.",
         "35. Earnings per share",
         "Basic and diluted loss per share Rs (12.40) 6.95"],
        ["38. Contingent liabilities and commitments (to the extent not provided for)",
         "(a) Claims against the Company not acknowledged as debts 210.30 190.15",
         "(b) Income tax demands under appeal 128.40 40.00",
         "(c) Bank guarantees given on behalf of Acme Holdings Private Limited 350.00 200.00",
         "(d) Capital commitments 75.20 90.10",
         "39. Financial instruments",
         "The carrying amounts of financial assets and liabilities approximate their fair values."],
        ["40. Related party disclosures",
         "As required by Ind AS 24, the names of related parties and the nature of relationship are as follows:",
         "Holding company: Acme Holdings Private Limited",
         "Subsidiaries: Acme Solar Private Limited",
         "Key Management Personnel: Mr. R. Sharma, Managing Director",
         "Transactions during the year 2025-26 2024-25",
         "Loans given to Acme Holdings Private Limited 85.00 20.00",
         "Purchases from Acme Solar Private Limited 140.25 98.10"],
        ["Outstanding balances as at the year end",
         "Loans receivable from Acme Holdings Private Limited 105.00 20.00",
         "Remuneration to Mr. R. Sharma 4.10 3.90",
         "41. Going concern",
         "The Company's current liabilities exceeded its current assets by Rs 310.55 crore as at 31st March, 2026."],
        ["42. Segment information",
         "The Company has two reportable segments: Power EPC and Water.",
         "Segment revenue Power EPC 1,980.40 Water 430.35",
         "Segment results Power EPC (40.20) Water 18.10",
         "Information about major customers",
         "Revenue from one customer, a state utility, amounted to Rs 1,108.95 crore, 46% of the Company's revenue",
         "(previous year Rs 1,060.00 crore, 40%). No other customer accounted for 10% or more of revenue."],
    ]


def auditor_consolidated(co: str) -> list[list[str]]:
    return [
        ["INDEPENDENT AUDITOR'S REPORT",
         f"To the Members of {co}",
         "Report on the Audit of the Consolidated Financial Statements",
         "Opinion",
         f"We have audited the accompanying consolidated financial statements of {co} (\"the Holding Company\") and its",
         "subsidiary (together \"the Group\"). In our opinion, they give a true and fair view.",
         "Key Audit Matters",
         "Key audit matters are those matters that were of most significance in our audit of the consolidated statements.",
         "1. Impairment of the subsidiary's solar assets of Rs 210.00 crore",
         "Information Other than the Consolidated Financial Statements and Auditor's Report Thereon",
         "The Holding Company's Board of Directors is responsible for the other information."],
        ["Report on Other Legal and Regulatory Requirements",
         "(xxi) In respect of the matters specified in clause (xxi) of paragraph 3 of the Companies (Auditor's Report) Order,",
         "2020 (CARO), the CARO report of Acme Solar Private Limited includes an adverse remark under clause (ix) on a default.",
         "We have audited the internal financial controls of the Group as required."],
        ["Consolidated Balance Sheet as at 31st March, 2026", "(Rs in crore)", "Total assets 4,620.80 4,380.25"],
        ["36. Contingent liabilities",
         "(a) Claims against the Group not acknowledged as debts 260.30 230.15",
         "(b) Income tax demands under appeal 140.40 52.00",
         "37. Related party transactions",
         "Names of related parties and nature of relationship: Holding company Acme Holdings Private Limited.",
         "Loans given to Acme Holdings Private Limited 85.00 20.00",
         "38. Segment information", "Segment revenue Power EPC 2,190.40 Water 430.35 Solar 120.00"],
    ]


def troubled() -> list[list[str]]:
    co = "Acme Infra Limited"
    pages = [["Acme Infra Limited", "Annual Report 2025-26", "Building the grid"], contents()]
    pages += [filler(n, "the company's history") for n in range(3, 8)]
    pages += board(co)
    pages += [filler(n, "corporate governance") for n in range(10, 23)]
    pages += auditor_standalone(co)
    pages += statements_standalone(co)
    pages += [filler(n, "other notes to the standalone statements") for n in range(40, 44)]
    pages += auditor_consolidated(co)
    pages += [filler(n, "the consolidated notes") for n in range(48, 52)]
    return pages


def clean() -> list[list[str]]:
    co = "Beta Foods Limited"
    pages = [["Beta Foods Limited", "Annual Report 2025-26"], contents()]
    pages += [filler(n, "the brands") for n in range(3, 20)]
    pages += [
        ["Independent Auditor's Report", f"To the Members of {co}", "Report on the Audit of the Financial Statements", "Opinion",
         f"We have audited the accompanying financial statements of {co}, which comprise the Balance Sheet as at 31 March 2026.",
         "In our opinion, the financial statements give a true and fair view.",
         "Basis for Opinion", "We conducted our audit in accordance with the Standards on Auditing.",
         "Key Audit Matters", "Key audit matters are those matters of most significance in our audit of the year ended 31 March 2026.",
         "Revenue recognition: discounts and rebates to distributors of Rs 312.00 crore.",
         "Information Other than the Financial Statements and Auditor's Report Thereon",
         "Management's Responsibility for the Financial Statements"],
        ["Annexure 'A' to the Independent Auditor's Report",
         "(i) (a) The Company has maintained proper records of Property, Plant and Equipment.",
         "(iii) The Company has not made investments in, provided any guarantee or security, or granted any loans to companies.",
         "(vii) (a) The Company has been regular in depositing undisputed statutory dues with the appropriate authorities.",
         "(ix) (a) The Company has not defaulted in the repayment of loans or other borrowings to any lender."],
        ["Balance Sheet as at 31 March 2026", "(All amounts in ₹ lakhs, unless otherwise stated)", "Total assets 1,210.40 1,105.20",
         "Capital work-in-progress 4 12.30 8.10"],
        ["Statement of Profit and Loss for the year ended 31 March 2026", "Revenue from operations 1,850.20", "Total income 1,880.10"],
        ["4. Capital work-in-progress ageing schedule",
         "Less than 1 year 1-2 years 2-3 years More than 3 years Total",
         "Projects in progress 12.30 - - - 12.30"],
        ["29. Contingent liabilities",
         "Claims against the Company not acknowledged as debts 4.20 3.90",
         "30. Related party disclosures", "Key management personnel: Ms. A. Rao, Managing Director", "Remuneration 3.10 2.90",
         "31. Segment information",
         "The Company has one operating segment, packaged foods, reviewed by the chief operating decision maker.",
         "No single customer accounted for 10% or more of the Company's revenue from operations."],
    ]
    pages += [filler(n, "the notes") for n in range(26, 34)]
    return pages


def pages_of(lines_pages: list[list[str]], co: str = "Acme Infra Limited") -> list[str]:
    head = HEADER.format(co=co)
    return ["\n".join([head] + lines + [f"Page {n} of {len(lines_pages)}"]) for n, lines in enumerate(lines_pages, start=1)]


def pdf(lines_pages: list[list[str]], co: str = "Acme Infra Limited") -> bytes:
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    head = HEADER.format(co=co)
    for n, lines in enumerate(lines_pages, start=1):
        y = 810
        c.setFont("Helvetica", 7)
        for ln in [head] + lines:
            c.drawString(20, y, ln[:160])
            y -= 11
        c.drawString(20, 20, f"Page {n} of {len(lines_pages)}")
        c.showPage()
    c.save()
    return buf.getvalue()


def scan_pdf(n: int) -> bytes:
    """A scanned report: `n` pages with no text layer."""
    import io
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for _ in range(n):
        c.rect(40, 40, 100, 100)
        c.showPage()
    c.save()
    return buf.getvalue()


def page_no(lines_pages: list[list[str]], first_line: str) -> int:
    """The page number (from 1) of the page whose lines start with `first_line` (the first such page)."""
    return next(i for i, p in enumerate(lines_pages, start=1) if p and p[0] == first_line)
