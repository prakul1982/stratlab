"""Release 48 (lane vr48, the outside review of the live R46 decks).

P1: every highest/lowest claim between layers is reproducible. The live R46 Chemicals deck said "median EBITDA margin is highest in Custom
synthesis manufacturers (22%) and lowest in Basic organic intermediates (9.5%)" with no company set or eligibility rule beside it ("the
comparability rationale is thin"). Each comparison the deck makes, or declines to make, now records its metric, each compared layer's
companies by name with its count, and the rules applied with their figures (the headline floor and coverage, one way of earning, one period
basis, and the capital-intensity test with each layer's capital for each unit of revenue and the threshold); an appendix page, "Comparison
basis", prints them and each page that ranks points to it.

P2: every provenance reference resolves. The publication gate's source item fails when a checked figure has no row on the "Figure sources"
pages, when a data-confidence row names checked figures with no reference to them, when a compared layer has no row of its companies, or when a
page reference finds no page (the live decks' findings cards pointed to "The latest quarter" and "Sector operating figures" pages that some
decks don't have, printed as nothing).

Every company here is synthetic; the layer names and margins are those of the live R46 Chemicals headline."""
from app.intel import theme_data as D
from scripts import deck_check
from tests.test_export import texts
from tests.test_r48_reconcile import chem_facts, chem_map, co

LAYERS = (("Custom synthesis manufacturers", "CS", 6, 22.0, 0.20), ("Basic organic intermediates", "BO", 8, 9.5, 0.04),
          ("Chlor-alkali and soda ash producers", "CA", 6, 15.0, 0.10))


def chem(debt=None, model=None):
    """Three layers of chemical makers: each company's EBITDA margin about its layer's, revenue growth by layer, debt `debt[prefix]` times
    revenue (capital for each unit of revenue), and the layers' way of earning (`model`: a theme_base.by_model dict for every layer)."""
    f, vc = {}, []
    for lname, pre, n, opm, grow in LAYERS:
        cos = []
        for i in range(n):
            sym, sales = f"{pre}{i}", 1000.0 + 50 * i
            x = co(sym, f"{lname.split()[0]} Chem {i} Ltd", sales, opm + (i % 3) - 1, sales * (opm - 8) / 100)
            for j, y in enumerate(x["years"]):
                y["sales"] = sales / (1 + grow) ** (3 - j)
            x["debt"] = x["years"][-1]["debt"] = sales * (debt or {}).get(pre, 1.0)
            f[sym] = x
            cos.append({"name": x["name"], "ticker": sym, "what": "makes chemicals"})
        # gl50 (R50, updated on purpose): the layers' way of earning read by default, else no layer is ranked
        vc.append({"layer": lname, "description": "Makes chemicals.", "companies": cos, "model": dict(model or {"id": "manufacturing", "family": "making"})})
    m = {"sector": "Chemicals", "value_chain": vc, "sub_themes": [], "placements": {"checked": True, "pending": 0, "left_out": 0,
                                                                                    "placed": sum(len(x["companies"]) for x in vc)}}
    return m, f


def it_text(b):
    return next(r["text"] for r in b["rules"] if r["rule"] == "capital intensity")


def table(slides, title):
    return [r for s in slides if s.title == title or s.title.startswith(title + " (") for b in s.blocks if b["kind"] == "table"
            for r in b["rows"] if not isinstance(r, dict)]



