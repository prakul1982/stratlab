"""The demo world's theme map (the browser tests' world): what the AI answers for a theme, for the check that each company does its layer's
work and for the check that a claim is still current, so the theme page (e2e/themes.spec.ts) shows a deep dive on made-up companies.

Everything the AI says here is made up; every figure on the page is worked out from the demo companies' own stored pages."""
import json
import time

THEME = "India steel and mining"
MAP = {
    "sector": THEME, "summary": "Steel makers depend on ore and coal from miners, and power plants run the furnaces.",
    "etfs": [], "core": "ore and coal turned into steel",
    "sub_themes": [
        {"name": "Flat steel", "detail": "Sheet steel for cars and appliances.", "companies": [{"name": "Tata Steel", "ticker": "TATASTEEL"}, {"name": "JSW Steel", "ticker": "JSWSTEEL"}]},
        {"name": "Coal mining", "detail": "Digging coal for steel and power.", "companies": [{"name": "Coal India", "ticker": "COALINDIA"}]},
        {"name": "Rare earth magnets", "detail": "Magnets for motors.", "companies": []}],
    "clusters": [], "screen": [],
    "value_chain": [
        {"layer": "Coal and metal mining", "description": "Miners dig coal and metal ore out of the ground; their margin follows what the ore sells for and how much machinery and land they need.",
         "companies": [{"name": "Coal India", "ticker": "COALINDIA"}]},          # Vedanta isn't named: it joins from its industry
        {"layer": "Steel making", "description": "Steel makers turn ore and coal into steel; capital needs are heavy and prices follow the world market.",
         "companies": [{"name": "Tata Steel", "ticker": "TATASTEEL"}, {"name": "JSW Steel", "ticker": "JSWSTEEL"}, {"name": "Steel Authority of India", "ticker": "SAIL"},
                       {"name": "Oil and Natural Gas Corporation", "ticker": "ONGC"}]},
        {"layer": "Power generation", "description": "Power generators sell electricity to the plants and the grid.", "companies": [{"name": "NTPC", "ticker": "NTPC"}]}],
    "tailwinds": [{"text": "Public spending on roads and rail raises the demand for steel.", "policy": "", "search": ""},
                  {"text": "The old steel export scheme extension supports sales abroad.", "policy": "Old steel scheme", "search": "Old steel scheme"}],
    "risks": [{"text": "Imports from abroad can pull domestic prices down.", "policy": "", "search": ""}],
}

# the exchange's basic industry of the demo theme's companies (the demo pages carry only a sector), so the theme's base (app/intel/
# theme_base.py: "India steel and mining" is Iron & Steel and the mining industries) is the companies of those industries; NTPC and
# ONGC are the AI's additions from other industries (NTPC kept in its own words, ONGC left out by its own); Vedanta, which the map
# doesn't name, is listed under its own industry
INDUSTRY = {"TATASTEEL": "Iron & Steel", "JSWSTEEL": "Iron & Steel", "SAIL": "Iron & Steel", "COALINDIA": "Coal", "VEDL": "Diversified Metals",
            "NTPC": "Power Generation", "ONGC": "Oil Exploration & Production"}


# the US demo theme: the answer was the Indian steel map whatever was asked, so a US theme opened on steel's words with no company at all. Apple is the one US company
# this world holds filings of (tests/fake_sec.py), so the theme is what its own words say it makes
US_THEME = "Smartphones"
US_MAP = {
    "sector": US_THEME, "summary": "Phone makers design the handset and have most of it built by others; services sold on the phone earn the higher margin.",
    "etfs": [], "core": "smartphones and what is sold on them",
    "sub_themes": [{"name": "Smartphone makers", "detail": "Designing and selling smartphones.", "companies": [{"name": "Apple", "ticker": "AAPL"}]}],
    "clusters": [], "screen": [],
    "value_chain": [{"layer": "Smartphone makers", "description": "Phone makers design smartphones and sell them; the margin follows the brand and the parts' cost.",
                     "companies": [{"name": "Apple", "ticker": "AAPL"}]}],
    "tailwinds": [{"text": "Phones that run AI on the device give owners a reason to change them.", "policy": "", "search": ""}],
    "risks": [{"text": "Owners keep their phones for longer.", "policy": "", "search": ""}],
}

# ...and a US theme whose one company this world holds nothing of, for the page of a theme with no figures yet
US_BARE = {
    **US_MAP, "sector": "Semiconductors", "summary": "Chip designers have their chips made by others; the newest designs earn the higher margin.",
    "core": "chips and their design",
    "sub_themes": [{"name": "Chip designers", "detail": "Designing chips that others make.", "companies": [{"name": "Nvidia", "ticker": "NVDA"}]}],
    "value_chain": [{"layer": "Chip designers", "description": "Designers sell chips that a foundry makes; the margin follows how new the design is.",
                     "companies": [{"name": "Nvidia", "ticker": "NVDA"}]}],
    "tailwinds": [{"text": "Data centres buy more chips for AI work.", "policy": "", "search": ""}],
    "risks": [{"text": "Chip orders rise and fall with their buyers' budgets.", "policy": "", "search": ""}],
}


def with_industries(rows: list[dict]) -> list[dict]:
    return [{**r, "industry": INDUSTRY[r["symbol"]]} if r.get("symbol") in INDUSTRY else r for r in rows]


SLOW_WORD = "slowly"           # a theme with this word is mapped as a busy provider would map it: after SLOW_SECONDS (LIVE3-001)
SLOW_SECONDS = 35              # past the 30 s at which a connection closed live


def answer(system: str, text: str) -> str | None:
    """The AI's reply to a theme prompt, or None when the prompt is not one of them."""
    if "mapping a sector or theme" in system:
        if SLOW_WORD in text.lower():
            time.sleep(SLOW_SECONDS)
        if "US-listed companies" in system:
            return json.dumps(US_BARE if "semiconductor" in text.lower() else US_MAP)
        return json.dumps(MAP)
    if "where listed companies belong" in system:
        body = json.loads(text.split("CHECKS:\n", 1)[1])
        return json.dumps({"checks": [{"id": f"{g}|{c['symbol']}", "does": c["symbol"] != "ONGC", "quote": " ".join(c["description"].split()[:9])}
                                      for c in body["companies"] for g in c["check_groups"]]})
    if "still current" in system:
        body = json.loads(text.split("CLAIMS:\n", 1)[1])
        return json.dumps({"claims": [{"id": c["id"], "status": "outdated" if "old steel" in c["claim"].lower() else "unclear", "headline": c["headlines"][0]["id"]}
                                      for c in body["claims"] if c["headlines"]]})
    return None
