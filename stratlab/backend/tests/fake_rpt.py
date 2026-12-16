"""Related-party transaction lines for the tests (cdeck3a): the SEBI Reg 23(9) format's columns, as a company files them inside its
integrated filing's XBRL (tests/fake_results_xbrl.py writes them into a document). Values in rupees, as the XBRL states them.

Two made-up companies:
- `steady()`: a manufacturer selling to its associate and paying its directors, no loans to the promoter group;
- `gensol_like()`: an EPC company modelled on the facts reported before Gensol Engineering's fall in 2025 (loans and advances to an entity
  of its promoters, growing each half-year, against flat sales to it). Made-up names and figures; the shape is the point."""

CR = 10_000_000


def line(counterparty, relation, typ, value_cr, closing_cr=None, nature=""):
    return {"counterparty": counterparty, "relation": relation, "type": typ, "value": value_cr * CR,
            "closing": closing_cr * CR if closing_cr is not None else None, "nature": nature}


def steady() -> list[dict]:
    return [line("Acme Components Private Limited", "Associate company", "Sale of goods", 120.0, 14.0),
            line("Acme Components Private Limited", "Associate company", "Purchase of goods", 40.0, 6.0),
            line("Mr. A. Founder", "Key Managerial Personnel (Managing Director)", "Remuneration", 4.5),
            line("Mrs. B. Founder", "Relative of KMP", "Rent paid", 0.6)]


def gensol_like(half: int) -> list[dict]:
    """The half-year `half` (0 the oldest): an advance to the promoters' entity that grows each half-year."""
    adv = [60.0, 150.0, 320.0, 610.0][min(half, 3)]
    return [line("Sunlit Mobility Private Limited", "Entity in which promoters are interested (promoter group)", "Loans given", adv, adv,
                 nature="Loan"),
            line("Sunlit Mobility Private Limited", "Entity in which promoters are interested (promoter group)", "Sale of services", 25.0, 9.0),
            line("Mr. P. Promoter", "Promoter and Managing Director", "Remuneration", 1.2),
            line("Sunlit Energy LLP", "Enterprise controlled by promoters", "Corporate guarantee given", 200.0 + 40 * half, 200.0 + 40 * half,
                 nature="")]
