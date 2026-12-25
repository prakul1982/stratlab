"""The name of an income-tax form for a financial year (Release 236): the Income-tax Rules, 2026 renumbered them for income from 1 April 2026
(tax year 2026-27). Every page, note and file that names one of these forms asks here, so the name follows the year and is changed in one place.
The pages' copy is lib/taxForms.ts (its unit test holds the two together)."""
NEW_FROM = 2026                      # the financial year the new names start with

# id: (before, from FY 2026-27)
FORMS = {
    "ftc": ("Form 67", "Form 44"),                       # foreign tax credit statement
    "no_tds": ("Form 15G or 15H", "Form 121"),           # the declaration that stops TDS when no tax is due
}
SECTIONS = {
    "interest_tds": ("section 194A", "section 393"),     # TDS on interest: the 1961 Act's, the 2025 Act's one TDS section
}


def form(which: str, fy: int) -> str:
    """"Form 67" for FY 2025-26, "Form 44" for FY 2026-27."""
    return FORMS[which][fy >= NEW_FROM]


def both(which: str) -> str:
    """The form's name for a note of no one year: "Form 44 (Form 67 for years before FY 2026-27)"."""
    old, new = FORMS[which]
    return f"{new} ({old} for years before FY 2026-27)"


def section(which: str, fy: int) -> str:
    return SECTIONS[which][fy >= NEW_FROM]
