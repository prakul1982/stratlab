"""deck171: a synthetic lender theme shaped like the live NBFC deck the owner reviewed on 11 Dec (a long theme name, eight long layer names, a
narrow layer table of long company names, long AI descriptions, a company with no stored figures, the catch-all "Other" group), so every
layout rule is checked where it broke. Synthetic names and figures only: none is tuned to a real company."""

THEME = "Non-bank lenders (NBFCs and housing finance companies)"

LAYERS = [
    ("Infrastructure and power-sector financiers", "IF", 8,
     "These companies lend to power, road and other infrastructure projects over long periods, and earn mainly the interest on those loans. "
     "Most of them borrow in bulk from banks and bond markets and lend the money on at a margin."),
    ("Housing finance", "HF", 6,
     "These lenders give home loans to salaried and self-employed borrowers, and loans against property to small businesses, and they earn "
     "the interest on those loans over many years."),
    ("Vehicle finance and small lending NBFCs", "VF", 6,
     "These companies lend against commercial vehicles, cars and two-wheelers, and earn mainly interest on the secured loans they give to "
     "transport operators and households in smaller towns."),
    ("Gold loan lenders and small NBFCs", "GL", 6,
     "These lenders give short loans against gold jewellery that borrowers pledge with them, and earn the interest on those loans."),
    ("Diversified consumer and SME lending", "DC", 7,
     "These companies lend to consumers and small businesses through unsecured and secured products and earn interest and fees on a wide "
     "range of loans."),
    ("Microfinance lenders", "MF", 5,
     "These lenders give small group-based loans to low-income borrowers, mostly women in rural and semi-urban areas, and collect repayments "
     "every week or month."),
    ("Investment and holding finance companies", "IH", 5,
     "These companies are investment and holding NBFCs, a few of them with group or capital-services arms, and they earn dividends, interest "
     "and gains on the investments on their books."),
]


def co(sym, name, what, verified=True):
    return {"ticker": sym, "name": name, "what": what, "industry": "Non Banking Financial Company (NBFC)", "base": True, "basis": "industry",
            "verified": verified}


# each layer's ROE and net margin close together, so a pair of columns' labels would touch
LEVELS = {"IF": (14.2, 0.27), "HF": (13.9, 0.26), "VF": (11.6, 0.137), "GL": (11.2, 0.214), "DC": (12.2, 0.166), "MF": (6.2, 0.089),
          "IH": (3.8, 0.164), "OT": (7.2, 0.294)}
