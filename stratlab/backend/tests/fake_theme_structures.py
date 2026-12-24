"""Synthetic themes of structures the earlier fixtures don't have (R27, shared by every lane): chemicals, real estate, telecom (India and the US),
US consumer retail, utilities and power, metals and mining, plus a US semiconductor theme of chip makers and design licensors, Indian insurers
of every type, Indian banks whose filings give NII / assets, and an Indian defence theme with a business update that states an order book.
Each builder returns (region, map, facts, extra) where extra holds the keyword arguments D.Sources and deck_of take (metrics=..., extra=...).
Facts only: no figure or name is tuned to a real company."""
from app.intel import sector_metrics as S
from tests.test_theme1 import facts


def co(sym, name, what="", industry=""):
    return {"ticker": sym, "name": name, "what": what, "industry": industry, "base": True, "basis": "industry", "verified": True}


def placements(n):
    return {"checked": True, "pending": 0, "placed": n, "total": n, "base": n, "named": 0, "added": 0, "confirmed": 0}


def model(family, n, line="They earn mainly from making and selling products of their own."):
    return {"id": "", "family": family, "line": line, "known": n, "of": n}


def _theme(sector, region, layers, fact_of, summary=""):
    """A map of AI layers [(layer, prefix, industry, n, model family or None)] and each company's facts from fact_of(i, sym, name, industry)."""
    m = {"sector": sector, "summary": summary or f"{sector} companies.", "value_chain": [], "sub_themes": [], "tailwinds": [], "risks": [],
         "generated_at": 1.0}
    f, k = {}, 0
    for layer, pre, ind, n, fam in layers:
        cos = [co(f"{pre}{i}", f"{layer.split()[0]} {pre} {i} {'Inc' if region == 'US' else 'Ltd'}", f"works in {layer.lower()}", ind) for i in range(n)]
        lay = {"layer": layer, "description": f"{layer}.", "companies": cos}
        if fam:
            lay["model"] = model(fam, n)
        m["value_chain"].append(lay)
        for i, c in enumerate(cos):
            f[c["ticker"]] = fact_of(k + i, c["ticker"], c["name"], ind)
        k += n
    m["placements"] = placements(k)
    return m, f


def _in(i, sym, name, ind, margins=(14, 15, 16, 17), grow=1.0):
    sales = [1000 + i * 40, 1100 + i * 40, 1210 + i * 40, round((1330 + i * 40) * grow)]
    return facts(sym, name, sales, [m + i * 1.5 for m in margins], [s // 10 for s in sales], cap=60000 - i * 2500, pe=24.0 + i, industry=("Industrials", ind))


def _us(i, sym, name, ind, margins=(20, 21, 22, 23)):
    return {**facts(sym, name, [900 + i * 30, 1000 + i * 30, 1100 + i * 30, 1250 + i * 30], [m + i % 4 for m in margins],
                    [90 + i, 100 + i, 115 + i, 130 + i * 2], cap=90000 - i * 4000, pe=30.0 + i, industry=(ind,)),
            "region": "US", "unit": "$ million"}


# ---------- India: the new structures, generic figures only ----------
def chemicals_in():
    m, f = _theme("Specialty chemicals", "IN", [("Specialty chemical makers", "SC", "Specialty Chemicals", 4, "making"),
                                                ("Agrochemical makers", "AG", "Pesticides & Agrochemicals", 3, "making"),
                                                ("Contract chemical manufacturing", "CM", "Specialty Chemicals", 3, "making")], _in)
    return "IN", m, f, {}


def real_estate_in():
    """Real estate, one developer with revenue growth from a small base (unusual growth: its base is said)."""
    def fact(i, sym, name, ind):
        if sym == "RD0":           # a developer whose sales grew from a small base (a jump over 60% is a series break: no growth shown)
            return facts(sym, name, [40, 45, 50, 75], [20, 22, 24, 30], [4, 5, 6, 9], cap=30000, pe=35.0, industry=("Realty", ind))
        return _in(i, sym, name, ind, margins=(24, 25, 26, 27))
    m, f = _theme("Real estate", "IN", [("Residential developers", "RD", "Residential, Commercial Projects", 5, "property"),
                                        ("Commercial landlords", "CL", "Real Estate Investment Trusts (REITs)", 3, "property")], fact)
    return "IN", m, f, {}


def telecom_in():
    m, f = _theme("Telecom", "IN", [("Mobile and broadband operators", "TO", "Telecom - Cellular & Fixed line services", 3, "capacity"),
                                    ("Towers and fibre", "TT", "Telecom - Infrastructure", 3, "capacity"),
                                    ("Telecom equipment makers", "TE", "Telecom - Equipment & Accessories", 3, "making")],
                  lambda i, s, n, ind: _in(i, s, n, ind, margins=(38, 40, 41, 42)))
    return "IN", m, f, {}


def utilities_in():
    m, f = _theme("Power utilities", "IN", [("Power generation", "PG", "Power Generation", 4, "utility"),
                                            ("Power transmission and distribution", "PT", "Power - Transmission", 3, "utility"),
                                            ("Gas distribution", "GD", "Gas Distribution", 3, "utility")],
                  lambda i, s, n, ind: _in(i, s, n, ind, margins=(28, 29, 30, 31)))
    return "IN", m, f, {}


def metals_in():
    m, f = _theme("Metals and mining", "IN", [("Steel makers", "ST", "Iron & Steel", 4, "making"),
                                              ("Non-ferrous metals", "NF", "Aluminium", 3, "making"),
                                              ("Miners", "MN", "Industrial Minerals", 3, "resources")],
                  lambda i, s, n, ind: _in(i, s, n, ind, margins=(16, 18, 20, 19)))
    return "IN", m, f, {}


# ---------- the US: telecom and retail with SEC figures ----------
def flow(val, end, start, form="10-K"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": end, "fy": int(end[:4]), "fp": "FY"}


def inst(val, end, form="10-K"):
    return {"end": end, "val": val, "form": form, "filed": end}


def companyfacts(rev=1000e6, capex=80e6, inv=None, cost=None, rd=None, rpo=None, sbc=50e6, cfo=250e6, deferred=None):
    """A US company's company facts for two fiscal years to Dec 2025: revenue, cash from operations, capital spending, and each optional figure."""
    a, b, a0, b0 = "2025-12-31", "2025-01-01", "2024-12-31", "2024-01-01"
    g = {"RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [flow(rev * 0.9, a0, b0), flow(rev, a, b)]}},
         "ShareBasedCompensation": {"units": {"USD": [flow(sbc, a, b)]}},
         "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [flow(cfo, a, b)]}},
         "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [flow(capex, a, b)]}}}
    if inv is not None:
        g["InventoryNet"] = {"units": {"USD": [inst(inv * 0.9, a0), inst(inv, a)]}}
    if cost is not None:
        g["CostOfRevenue"] = {"units": {"USD": [flow(cost * 0.9, a0, b0), flow(cost, a, b)]}}
    if rd is not None:
        g["ResearchAndDevelopmentExpense"] = {"units": {"USD": [flow(rd * 0.9, a0, b0), flow(rd, a, b)]}}
    if rpo is not None:
        g["RevenueRemainingPerformanceObligation"] = {"units": {"USD": [inst(rpo[0], a0), inst(rpo[1], a)]}}
    if deferred is not None:
        g["ContractWithCustomerLiability"] = {"units": {"USD": [inst(deferred[0], a0), inst(deferred[1], a)]}}
    return {"cik": 1, "entityName": "X", "facts": {"us-gaap": g}}


def us_piece(cf) -> dict:
    got = S.us_figures(cf)
    end = got.pop("_end", None)
    return {"family": "us", "end": end, "metrics": got}


def reader_of(pieces):
    return lambda sym, fam: pieces.get(sym)


def telecom_us():
    m, f = _theme("US telecom", "US", [("Wireless and cable operators", "UT", "Radiotelephone Communications", 3, "capacity"),
                                       ("Network equipment makers", "UE", "Telephone & Telegraph Apparatus", 3, "making")], _us)
    pieces = {s: us_piece(companyfacts(capex=(180e6 if s.startswith("UT") else 40e6) + i * 5e6, inv=None if s.startswith("UT") else 90e6,
                                       cost=600e6, rd=None if s.startswith("UT") else 120e6)) for i, s in enumerate(sorted(f))}
    return "US", m, f, {"metrics": reader_of(pieces)}


def retail_us():
    m, f = _theme("US consumer retail", "US", [("Store chains", "RS", "Retail-Variety Stores", 4, "resale"),
                                               ("Online retailers", "RO", "Retail-Catalog & Mail-Order Houses", 3, "resale")],
                  lambda i, s, n, ind: _us(i, s, n, ind, margins=(12, 12, 13, 13)))
    pieces = {s: us_piece(companyfacts(capex=30e6 + i * 2e6, inv=120e6 + i * 10e6, cost=700e6, sbc=10e6)) for i, s in enumerate(sorted(f))}
    return "US", m, f, {"metrics": reader_of(pieces)}


STRUCTURES = {"chemicals (IN)": chemicals_in, "real estate (IN)": real_estate_in, "telecom (IN)": telecom_in, "telecom (US)": telecom_us,
              "consumer retail (US)": retail_us, "utilities and power (IN)": utilities_in, "metals and mining (IN)": metals_in}
