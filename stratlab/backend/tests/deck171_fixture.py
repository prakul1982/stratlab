"""deck171: a synthetic lender theme shaped like the live NBFC deck the owner reviewed on 11 Dec (a long theme name, eight long layer names, a
narrow layer table of long company names, long AI descriptions, a company with no stored figures, the catch-all "Other" group), so every
layout rule is checked where it broke. Synthetic names and figures only: none is tuned to a real company."""
from app.intel import theme_base as B
from tests.test_r18_deck import deck_of
from tests.test_theme1 import facts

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
# long registered names, as an exchange files them (two long words that can't share a narrow cell's line)
MF_NAMES = ["Brightwater Creditaccess Grameen Ltd", "Sunvale Creditcare Network Ltd", "Hillcrest Microfin Ltd", "Riverbend Finance Ltd",
            "Meadowlark Sphoorty Financial Ltd"]


def co(sym, name, what, verified=True):
    return {"ticker": sym, "name": name, "what": what, "industry": "Non Banking Financial Company (NBFC)", "base": True, "basis": "industry",
            "verified": verified}


def lender_facts(sym, name, i, k, roe, net_frac):
    sales = 1000.0 + 700 * ((i * 7 + k * 3) % 11)
    profit = round(sales * net_frac, 1)
    return {**facts(sym, name, [sales * 0.7, sales * 0.8, sales * 0.9, sales], [None] * 4, [profit * 0.7, profit * 0.8, profit * 0.9, profit],
                    cap=90000 - (i * 9 + k) * 1000, pe=18.0 + k, roce=None, de=None,
                    industry=("Financial Services", "Non Banking Financial Company (NBFC)")),
            "bank": True, "roe": roe, "pb": 1.2 + 0.1 * k,
            "lender": {"gnpa": 1.0 + 0.3 * k, "nnpa": 0.4 + 0.1 * k, "nii_assets": 5.0 + 0.6 * k + 0.2 * i, "roa": 2.0, "year": "Mar 2026"}}


# each layer's ROE and net margin close together, so a pair of columns' labels would touch
LEVELS = {"IF": (14.2, 0.27), "HF": (13.9, 0.26), "VF": (11.6, 0.137), "GL": (11.2, 0.214), "DC": (12.2, 0.166), "MF": (6.2, 0.089),
          "IH": (3.8, 0.164), "OT": (7.2, 0.294)}


def live_lenders(theme: str = THEME):
    """(region, map, facts): seven named layers, the "Other" group, a shell with no figures in the gold-loan layer."""
    m = {"sector": theme, "summary": "Lenders outside the banking system: infrastructure, housing, vehicle, gold, consumer and microfinance lenders.",
         "value_chain": [], "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0}
    f = {}
    for i, (layer, p_, n, desc) in enumerate(LAYERS):
        names = MF_NAMES if p_ == "MF" else [f"{layer.split()[0]} Capital Finance {k} Ltd" for k in range(n)]
        cos = [co(f"{p_}{k}", names[k], f"provides {layer.lower()} loans") for k in range(n)]
        if p_ == "GL":           # a shell the map placed, its stored page with nothing filed: zeros where no figure is
            cos.append(co("GLX", "Grand Canyon Spirits Distillery Ltd", "provides gold loan lenders and small nbfcs loans"))
        m["value_chain"].append({"layer": layer, "description": desc, "companies": cos})
        roe0, net0 = LEVELS[p_]
        for k, c in enumerate(cos):
            if c["ticker"] == "GLX":
                f["GLX"] = {**facts("GLX", c["name"], [1, 1, 1, 1], [None] * 4, [0, 0, 0, 0], cap=600, pe=None, roce=None, de=None,
                                    industry=("Financial Services", "Non Banking Financial Company (NBFC)")),
                            "net_margin": None, "bank": True, "roe": 0.0, "pb": None, "lender": {"nii_assets": 0.0, "roa": 0.0, "year": "Mar 2026"}}
                f["GLX"]["years"] = [{**y, "sales": 0, "profit": 0} for y in f["GLX"]["years"]]
                continue
            f[c["ticker"]] = lender_facts(c["ticker"], c["name"], i, k, roe0 + (k - n // 2) * 0.4, net0 + (k - n // 2) * 0.01)
    rest = [co(f"OT{k}", f"Assorted Credit Services {k} Ltd", "provides loans and advisory services") for k in range(5)]
    m["value_chain"].append({"layer": B.other_label(theme), "description": "", "official": True, "basis": "rest", "companies": rest})
    for k, c in enumerate(rest):
        f[c["ticker"]] = lender_facts(c["ticker"], c["name"], 8, k, LEVELS["OT"][0] + (k - 2) * 0.4, LEVELS["OT"][1] + (k - 2) * 0.01)
    total = sum(len(x["companies"]) for x in m["value_chain"])
    m["placements"] = {"checked": True, "pending": 0, "placed": total, "total": total, "base": total, "named": 0, "added": 0, "confirmed": 0}
    return "IN", m, f


def live_deck(theme: str = THEME):
    return deck_of(*live_lenders(theme))
