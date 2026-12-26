"""metal250 (the owner's live US Gold miners deck, 27 Dec 2026): a theme named for one metal is of the companies that mine it. The deck counted a steelmaker, coal and
sand companies (all filed under mining) and left out Newmont and Barrick, which sat in a part named for exploration."""
import pytest

from app.intel import theme_data as D
from app.intel import theme_metal as T
from app.intel import theme_routes as R
from app.theme_engine import universe as U

GOLD, COAL, METAL = "Gold And Silver Ores", "Bituminous Coal & Lignite Surface Mining", "Metal Mining"
WORDS = {
    "NEM": "Newmont Corporation is primarily a gold producer with significant operations in the United States, Ghana and Australia.",
    "AEM": "Agnico Eagle Mines Limited is a Canadian gold producer with operations in Canada, Finland, Australia and Mexico.",
    "HYMC": "We are a U.S.-based gold and silver exploration stage issuer that owns the Hycroft Mine in Nevada.",
    "CLF": "We are a leading North America-based steel producer. We are vertically integrated from the mining of iron ore to finished steel.",
    "CNR": "We are a world-class producer and exporter of high-quality, low-cost coals, including metallurgical and thermal coals.",
    "FCX": "We are a leading international metals company with the objective of being foremost in copper. Grasberg is one of the largest copper and gold deposits.",
    "SND": "We are a fully integrated frac and industrial sand supply and services company.",
}


@pytest.mark.parametrize("theme, fam", [("Gold miners", "gold and silver"), ("US gold mining companies", "gold and silver"), ("Lithium", "lithium"), ("Copper miners", "copper"),
                                        ("Rare earths", "rare earths"), ("India steel and mining", ""), ("Metals and mining", ""), ("Gold loans", ""), ("Coal power", ""),
                                        ("Steel and metals", ""), ("Copper and lithium", ""), ("Nuclear and SMRs", ""), ("Private banks", ""), ("", "")])
def test_only_a_theme_named_for_one_metal_is_one(theme, fam):
    assert T.family(theme) == fam and bool(T.mark(theme)) == bool(fam)


@pytest.mark.parametrize("sym, industry, how", [("NEM", GOLD, "own"), ("HYMC", GOLD, "own"), ("CLF", METAL, "other"), ("CNR", "Silver Ores", "other"), ("FCX", METAL, "part"),
                                                ("SND", "Mining & Quarrying Of Nonmetallic Minerals (No Fuels)", "other")])
def test_a_companys_own_words_say_its_metal_before_its_official_industry_does(sym, industry, how):
    assert T.stands("Gold miners", sym, industry, WORDS[sym])[0] == how
    assert T.stands("Metals and mining", sym, industry, WORDS[sym]) == ("", "")


def test_a_company_with_no_words_stands_on_its_industry_or_is_not_known():
    filings = "From its own filings: Annual report (40-F)."
    assert T.stands("Gold miners", "Equinox", GOLD, filings)[0] == "own"
    assert T.stands("Gold miners", "Some Mining", METAL, filings)[0] == T.stands("Gold miners", "Some Mining", METAL, None)[0] == "unknown"
    assert T.stands("Gold miners", "New Gold Inc", METAL, None)[0] == "own"
    assert T.stands("Gold miners", "Atlas Lithium", GOLD, "Atlas Lithium holds lithium claims, and once held gold.")[0] == "part"


def test_a_producer_never_stays_among_the_explorers():
    parts = [("Exploration and development miners", [1.0]), ("Major gold producers", [11900.0]), ("Gold, silver and specialty metal producers", [2070.0, 900.0]), ("Royalty and streaming", [22000.0])]
    assert T.producing_part("Exploration and development miners", 22669, True, parts) == "Major gold producers"
    assert T.producing_part("Exploration and development miners", 1100, True, parts) == "Gold, silver and specialty metal producers"
    assert not T.producing_part("Exploration and development miners", 3, False, parts) and not T.producing_part("Major gold producers", 22669, True, parts)


class Src:
    ind = {"NEM": GOLD, "AEM": GOLD, "HYMC": GOLD, "CLF": METAL, "CNR": "Silver Ores", "FCX": METAL, "SND": METAL}
    rev = {"NEM": 22669.0, "AEM": 11900.0, "CLF": 18600.0, "CNR": 4100.0, "FCX": 25000.0, "SND": 330.0}

    def index_rows(self):
        return [{"symbol": s, "name": s, "industry": i} for s, i in self.ind.items()]

    def facts(self, s):
        return {"name": s, "industry": self.ind[s], "revenue": self.rev.get(s), "years": [{"sales": self.rev[s], "opm": 40}] if s in self.rev else []}

    def about(self, s):
        return WORDS.get(s)

    def segments(self, s):
        return []


def test_the_theme_counts_its_own_miners_and_no_other():
    part = lambda n, d, *xs: {"layer": n, "description": d, "companies": [{"ticker": s, "name": s} for s in xs]}      # noqa: E731
    m = {"sector": "Gold miners", "region": "US", "placements": {"industries": [GOLD, METAL, "Silver Ores"]}, "value_chain": [
        part("Major gold producers", "Large miners that sell gold from many mines.", "AEM"),
        part("Exploration and development miners", "They look for gold deposits and develop them.", "NEM", "HYMC", "CLF", "CNR", "FCX", "SND")]}
    b = U.build("US", "Gold miners", m, Src()).membership
    names = {x.id: x.name for x in b.layers}
    got = {d.symbol: (d.role, names.get(d.layer_id)) for d in b.decisions}
    assert got["NEM"] == got["AEM"] == ("core", "Major gold producers")
    assert got["HYMC"][0] == "core" and {got[s][0] for s in ("CLF", "CNR", "SND")} == {"excluded"} and got["FCX"][0] == "adjacent"


def test_a_kept_page_from_before_the_rules_is_never_the_metal_themes_page():
    m = {"generated_at": 1, "placements": {"placed": 3}}
    assert R.dive_key("US", "gold miners", {**m, "sector": "Gold miners"})[-1] == "metal1"
    assert "metal1" not in R.dive_key("US", "software", {**m, "sector": "Software"})
    assert D.theme_metal is T


# ---------- word250: one wide word is no membership (the live Utilities counted Havells, a dye maker and a gearbox maker for the word "power") ----------
POWER = {"NTPC": ("Power Generation", "NTPC Ltd is primarily involved in generation and sale of bulk power to state power utilities."),
         "TORNTPOWER": ("Integrated Power Utilities", "Torrent Power Ltd is an integrated power utility with presence across generation, transmission and distribution of power."),
         "HAVELLS": ("Consumer Electronics", "Havells India Ltd is a power distribution equipment and consumer durables company making fans, lights and switches."),
         "BHAGERIA": ("Dyes And Pigments", "Bhageria Industries Ltd is in the business of dyes, dye intermediates and solar power."),
         "ATGL": ("LPG/CNG/PNG/LNG Supplier", "Adani Total Gas is engaged in city gas distribution business and supplies natural gas.")}


def test_one_wide_word_of_its_description_makes_no_company_of_another_industry_the_themes():
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe import classify as CL
    from app.theme_engine.universe.candidates import Cand
    phrases = [{"said": p, "norm": p, "of": "theme"} for p in ("power", "city gas distribution")]
    ctx = CL.Ctx(region="IN", theme="Utilities", theme_id="utilities", layers=[LayerDef(id="generation", name="Power generation", family="", order=0)], phrases=phrases,
                 theme_industries=["Power Generation", "Integrated Power Utilities"])

    def only(sym, hit, **kw):
        c = Cand(symbol=sym, name=sym, industry=[POWER[sym][0]], about=POWER[sym][1])
        f = {"hit": hit, "industry_theme": POWER[sym][0] in ctx.theme_industries, "map_placed": False, "seg": None, **kw}
        return CL.one_word_only(c, f, ctx)
    assert only("HAVELLS", "power") and only("BHAGERIA", "power")
    assert not only("NTPC", "power") and not only("TORNTPOWER", "power")                  # of the theme's own industries
    assert not only("ATGL", "city gas distribution")                                      # a whole phrase says its business
    assert not only("HAVELLS", "utilities") and not only("HAVELLS", "power", map_placed=True) and not only("HAVELLS", "power", seg={"pct": 80})
