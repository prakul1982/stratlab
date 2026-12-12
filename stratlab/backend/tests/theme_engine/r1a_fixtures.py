"""Builder A's fixtures (release 1): themes shaped like the golden set's, for stage A's tests.

- `ac()`: the owner's "Air conditioners (room ACs and cooling components) in India" of 11 Dec, from the stored public pages of the
  companies involved (fixtures/air_conditioners.json: name, stored profile, revenue, market value, the segments the profile states; JCHAC's
  page is not found). The map is the live map's shape: two AI layers, the "Other" group holding Hindalco (aluminium) and Havells.
- `banks()`, `two_wheelers()`, `fmcg()`: synthetic themes of other shapes (an industry-led theme with no AI layers; a product theme with a
  steel maker in its "Other" group; a theme with a conglomerate whose one segment is the theme's). Generic names and figures.
- `FakeAI`: a scripted model standing in for the provider (no live call in any test): it answers each prompt from a table of verdicts, so
  its answers can be recorded and replayed like the golden set's answers.json.gz."""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.intel import theme_data as D
from tests.test_theme1 import TODAY, facts

AC = "Air conditioners (room ACs and cooling components) in India"
FIX = Path(__file__).with_name("fixtures")


def _rows(companies):
    return [{"symbol": c["symbol"], "name": c["name"], "sector": c.get("sector", ""), "industry": c["industry"], "market_cap": c["cap_cr"] * 1e7}
            for c in companies]


class World:
    """A theme's stored world: pages (facts), descriptions, segments, the index, page status."""

    def __init__(self, companies: list[dict], m: dict, listed=None):
        self.companies = {c["symbol"]: c for c in companies}
        self.m = m
        self.pages = {}
        for c in companies:
            if c.get("page", "ok") != "ok" or not c.get("revenue_cr"):
                continue
            rev = list(c["revenue_cr"])
            while len(rev) < 4:
                rev.insert(0, round(rev[0] * 0.9))
            ind = (c.get("sector") or "", c["industry"])
            self.pages[c["symbol"]] = facts(c["symbol"], c["name"], rev, [10, 10, 10, c.get("margin", 10)], [round(x * 0.05) for x in rev],
                                            cap=c["cap_cr"], pe=40.0, industry=ind)
        self.rows = _rows(companies)
        self.listed_ = listed

    def about(self, s):
        c = self.companies.get(s)
        return c.get("about") if c else None

    def segments(self, s):
        c = self.companies.get(s)
        return (c or {}).get("segments") or None

    def src(self):
        return D.Sources(TODAY, facts=self.pages.get, index_rows=lambda: self.rows, about=self.about, segments=self.segments,
                         listed=(lambda: self.listed_))

    def descriptions(self):
        return [(c["symbol"], c["name"], c["about"], c["cap_cr"]) for c in self.companies.values() if c.get("about")]

    def page_status(self, s):
        c = self.companies.get(s)
        return (c or {}).get("page", "ok") if c else "missing"

    def readers(self, **kw):
        return {"descriptions": self.descriptions(), "page_status": self.page_status, "must_lists": [], "segment_pool": [
            (c["symbol"], c["name"], c["segments"]) for c in self.companies.values() if c.get("segments")], **kw}


def _c(sym, name, what="", industry="", basis="list", base=True, verified=True):
    return {"ticker": sym, "name": name, "what": what, "industry": industry, "base": base, "basis": basis, "verified": verified}


def ac() -> World:
    d = json.loads((FIX / "air_conditioners.json").read_text(encoding="utf-8"))
    cs = {c["symbol"]: c for c in d["companies"]}

    def mc(s):
        return _c(s, cs[s]["name"], cs[s]["about"][:160], cs[s]["industry"])
    m = {"sector": AC, "summary": "Room air conditioner demand rises with heat and incomes.",
         "value_chain": [
             {"layer": "Contract manufacturers and component makers", "description": "They assemble ACs and make coils for brand owners.",
              "companies": [mc("AMBER"), mc("EPACK"), mc("PGEL")]},
             {"layer": "Branded consumer AC sellers", "description": "They sell branded room ACs through dealers.",
              "companies": [mc("VOLTAS"), mc("BLUESTARCO")]},
             {"layer": "Other air conditioner companies", "description": "", "official": True, "basis": "rest",
              "companies": [_c("HINDALCO", cs["HINDALCO"]["name"], "", "Aluminium"), mc("HAVELLS")]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "placed": 7, "total": 7, "industries": [], "industries_by": "ai"}}
    return World(d["companies"], m)


# ---------- the scripted model ----------
def _sentence(text: str, has: str) -> str:
    """The sentence of `text` holding `has`, verbatim."""
    i = text.lower().find(has.lower())
    if i < 0:
        return ""
    s = max(text.rfind(". ", 0, i) + 2, 0) if text.rfind(". ", 0, i) >= 0 else 0
    e = text.find(". ", i)
    return text[s:(e + 1 if e >= 0 else len(text))].strip()


class FakeAI:
    """Answers each prompt by its system text: concept terms, layers (a first proposal and its repair), classify and the second pass.
    `verdicts`: {symbol: (role, layer name, words its quote holds, confidence)}; `layers`: the proposal, `bad_first`: a first proposal that
    breaks the contract (the repair then answers `layers`); `challenge`: {symbol: (role, words or "", why)} the second pass disputes."""

    def __init__(self, terms, layers, verdicts, about, bad_first=None, challenge=None):
        self.terms, self.layers, self.verdicts, self.about = terms, layers, verdicts, about
        self.bad_first, self.challenge = bad_first, challenge or {}
        self.calls: list[str] = []

    def __call__(self, system: str, text: str):
        if "expand a stock-market theme" in system:
            self.calls.append("terms")
            return {"terms": list(self.terms)}
        if "design the layers" in system:
            repair = "PROBLEMS" in system
            self.calls.append("layers_repair" if repair else "layers")
            return {"layers": self.bad_first if (self.bad_first and not repair) else self.layers}
        ids = {x["name"]: x["id"] for x in json.loads(re.search(r"LAYERS: (\[.*?\])\n", text).group(1))}
        comps = json.loads(text.split("COMPANIES: ", 1)[1])
        if "place listed companies" in system:
            self.calls.append("classify")
            out = []
            for c in comps:
                v = self.verdicts.get(c["symbol"])
                if v is None:
                    out.append({"symbol": c["symbol"], "role": "excluded", "layer": "", "confidence": "medium", "quote": ""})
                    continue
                role, lname, words, conf = v
                out.append({"symbol": c["symbol"], "role": role, "layer": ids.get(lname, ""), "confidence": conf,
                            "quote": _sentence(self.about(c["symbol"]) or "", words) if words else ""})
            return {"answers": out}
        if "check another analyst" in system:
            self.calls.append("adversarial")
            out = []
            for c in comps:
                ch = self.challenge.get(c["symbol"])
                if ch is None:
                    out.append({"symbol": c["symbol"], "agree": True})
                else:
                    role, words, why = ch
                    out.append({"symbol": c["symbol"], "agree": False, "role": role, "layer": "",
                                "quote": _sentence(self.about(c["symbol"]) or "", words) if words else "", "why": why})
            return {"checks": out}
        raise AssertionError("unexpected prompt")


AC_TERMS = ["room air conditioner", "split AC", "window AC", "inverter air conditioner", "HVAC", "VRF", "chillers", "central air conditioning",
            "heat exchangers", "air compressors", "home appliances"]
AC_LAYERS = [
    {"name": "Room AC brands", "role": "core", "definition": "Companies that sell branded room air conditioners.",
     "includes": ["room air conditioners", "split ACs", "inverter ACs"], "excludes": ["air coolers"],
     "expected": ["VOLTAS", "BLUESTARCO", "LGEINDIA", "WHIRLPOOL"]},
    {"name": "AC contract manufacturers", "role": "core", "definition": "Companies that design and make ACs and their parts for brands.",
     "includes": ["OEM", "ODM", "contract manufacturing", "heat exchangers"], "excludes": ["aluminium smelting"],
     "expected": ["AMBER", "EPACK", "PGEL"]},
]
AC_BAD = [
    {"name": "Room ac brands", "role": "core", "definition": "", "includes": ["room air conditioners"], "excludes": [],
     "expected": ["VOLTAS", "BLUESTARCO", "LGEINDIA"]},
    {"name": "AC component makers and distributors", "role": "core", "definition": "", "includes": ["components"], "excludes": [],
     "expected": ["AMBER", "EPACK", "PGEL"]},
    {"name": "Other AC companies", "role": "core", "definition": "", "includes": [], "excludes": [], "expected": ["HINDALCO", "HAVELLS"]},
]
AC_VERDICTS = {
    "VOLTAS": ("core", "Room AC brands", "business of air conditioning", "high"),
    "BLUESTARCO": ("core", "Room AC brands", "service provider for air conditioning", "high"),
    "LGEINDIA": ("core", "Room AC brands", "inverter air conditioners", "medium"),
    "AMBER": ("core", "AC contract manufacturers", "Room Air Conditioner market", "high"),
    "EPACK": ("core", "AC contract manufacturers", "Original Design Manufacturer (ODM) of room air conditioners", "high"),
    "PGEL": ("core", "AC contract manufacturers", "manufactures air conditioners", "high"),
    "WHIRLPOOL": ("core", "Room AC brands", "", "medium"),                    # the AI knows; its stored words don't say
    "HINDALCO": ("supplier", "", "production of Aluminium and Copper", "high"),
    "HAVELLS": ("adjacent", "Room AC brands", "Air Conditioners", "medium"),
    "SYMPHONY": ("excluded", "", "air coolers", "high"),
    "CROMPTON": ("excluded", "", "", "medium"),
    "ELGIEQUIP": ("core", "AC contract manufacturers", "Air Compressors", "low"),   # a wrong answer the veto catches
    "KIRLOSENG": ("excluded", "", "", "high"),
    "JCHAC": ("core", "Room AC brands", "room air conditioners", "high"),
}


def ac_ai(**kw) -> FakeAI:
    w = ac()
    return FakeAI(AC_TERMS, AC_LAYERS, AC_VERDICTS, w.about, **kw)


# ---------- synthetic themes of other shapes ----------
def _co(sym, name, industry, about, rev, cap, segments=(), sector="", page="ok"):
    return {"symbol": sym, "name": name, "sector": sector, "industry": industry, "cap_cr": cap, "revenue_cr": [rev * 0.8, rev * 0.9, rev * 0.95, rev],
            "about": about, "segments": [{"name": n, "share_pct": p} for n, p in segments], "page": page}


BANKS = "Private banks"


def banks() -> World:
    """An industry-led theme: the map's one layer is the official industry (no AI layers); a bank of a stored index list the map missed; a
    non-bank lender of another industry whose words say it lends; a delisted bank."""
    ind = "Private Sector Bank"
    cs = [_co(f"PB{i}", f"Pvt Bank {i} Ltd", ind, f"Pvt Bank {i} Ltd is a private sector bank offering retail, corporate and treasury banking "
              f"through {300 + i * 50} branches.", 40000 - i * 5000, 300000 - i * 40000) for i in range(5)]
    cs.append(_co("PBX", "Pvt Bank X Ltd", ind, "Pvt Bank X Ltd is a private sector bank serving small businesses.", 6000, 30000))
    cs.append(_co("NBF1", "Lend Fin Ltd", "Non Banking Financial Company (NBFC)", "Lend Fin Ltd is a non-banking finance company that gives "
                  "vehicle and gold loans.", 9000, 60000))
    cs.append(_co("OLDB", "Old Private Bank Ltd", ind, "Old Private Bank Ltd was a private sector bank.", 1000, 2000))
    m = {"sector": BANKS, "value_chain": [{"layer": ind, "official": True, "basis": "industry", "description": "",
                                          "companies": [_c(c["symbol"], c["name"], c["about"][:120], ind, basis="industry")
                                                        for c in cs if c["industry"] == ind and c["symbol"] not in ("PBX",)]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "industries": [ind], "industries_by": "list"}}
    listed = {"symbols": {c["symbol"] for c in cs if c["symbol"] != "OLDB"}, "day": "2026-12-10"}
    w = World(cs, m, listed=listed)
    w.pages["OLDB"]["price_at"] = "2025-01-10"
    return w


TW = "Two-wheelers (motorcycles and scooters) in India"


def two_wheelers() -> World:
    """depth184's second shape: AI layers of makers and component makers, a large steel maker with no words of its own in "Other"."""
    cs = [_co(f"TWM{i}", f"Moto {i} Ltd", "2/3 Wheelers", f"Moto {i} Ltd manufactures motorcycles and scooters sold through dealers.",
              9000 - 1000 * i, 30000 - 3000 * i, sector="Automobile") for i in range(3)]
    cs += [_co(f"TWC{i}", f"Part {i} Ltd", "Auto Components & Equipments", f"Part {i} Ltd makes brakes and suspension for two-wheelers.",
               4000 - 500 * i, 9000 - 500 * i, sector="Automobile") for i in range(3)]
    cs.append(_co("STEL", "Stel Steel Ltd", "Iron & Steel", "", 150000, 300000, sector="Metals & Mining"))
    cs.append(_co("EVTW", "Volt Ride Ltd", "2/3 Wheelers", "Volt Ride Ltd designs and sells electric scooters.", 1500, 8000, sector="Automobile"))

    def mc(c, **kw):
        return _c(c["symbol"], c["name"], c["about"][:120], c["industry"], **kw)
    m = {"sector": TW, "value_chain": [
        {"layer": "Motorcycle and scooter makers", "description": "They make and sell two-wheelers.", "companies": [mc(c) for c in cs[:3]]},
        {"layer": "Two-wheeler component makers", "description": "They make parts for two-wheeler makers.", "companies": [mc(c) for c in cs[3:6]]},
        {"layer": "Other two-wheeler companies", "description": "", "official": True, "basis": "rest", "companies": [mc(cs[6])]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "industries": [], "industries_by": "ai"}}
    return World(cs, m)


FMCG = "FMCG (packaged foods and personal care) in India"


def fmcg() -> World:
    """A theme with a conglomerate: one segment of a cigarettes-hotels-paper group is FMCG (28% of revenue), another group's FMCG segment
    is 12% (too small to count it by), and a pure FMCG maker without segments."""
    ind = "Packaged Foods"
    cs = [_co(f"FD{i}", f"Food {i} Ltd", ind, f"Food {i} Ltd makes packaged foods: biscuits, noodles and snacks sold in grocery stores.",
              12000 - 1500 * i, 90000 - 10000 * i, sector="FMCG") for i in range(3)]
    cs += [_co(f"PC{i}", f"Care {i} Ltd", "Personal Care", f"Care {i} Ltd makes personal care products: soaps, shampoos and creams.",
               8000 - 1000 * i, 60000 - 8000 * i, sector="FMCG") for i in range(3)]
    cs.append(_co("CONGL", "Congl Industries Ltd", "Diversified", "Congl Industries Ltd runs cigarettes, hotels, paperboards and packaged foods "
                  "businesses.", 70000, 500000, segments=[("Cigarettes", 45.0), ("FMCG - Others", 28.0), ("Agri business", 12.0),
                                                           ("Paperboards", 10.0), ("Hotels", 5.0)], sector="Diversified"))
    cs.append(_co("CHEMX", "Chemx Ltd", "Commodity Chemicals", "Chemx Ltd makes soda ash, salt and packaged foods for grocery stores.", 15000,
                  40000, segments=[("Chemicals", 80.0), ("Consumer products", 12.0), ("Others", 8.0)], sector="Chemicals"))

    def mc(c):
        return _c(c["symbol"], c["name"], c["about"][:120], c["industry"])
    m = {"sector": FMCG, "value_chain": [
        {"layer": "Packaged food makers", "description": "They make packaged foods.", "companies": [mc(c) for c in cs[:3]] + [mc(cs[6])]},
        {"layer": "Personal care makers", "description": "They make personal care products.", "companies": [mc(c) for c in cs[3:6]]},
        {"layer": "Other FMCG companies", "description": "", "official": True, "basis": "rest", "companies": [mc(cs[7])]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "industries": [ind, "Personal Care"], "industries_by": "ai"}}
    return World(cs, m)
