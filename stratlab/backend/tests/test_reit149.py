"""reit149 (LIVE25 A: the REITs deck ranked its layers on ROE, a figure depreciation of the buildings sets): property owners' layers with no
EBITDA ranking are set side by side on FFO as a share of revenue, of one FFO basis, before ROE; a lender's still on ROE."""
from app.intel import theme_data as D
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)

PROPERTY = {"family": "property", "primary": "landlord"}


def co(i, layer, ffo=None, roe=10.0, basis="derived"):
    return {"symbol": f"{layer[:2]}{i}", "name": f"{layer} {i}", "revenue": 1000.0 + i, "profit": 100.0, "roe": roe + i * 0.1,
            "status": "verified", **({"ffo_share": ffo + i * 0.2, "p_ffo": 14.0, "ffo_basis": basis} if ffo is not None else {})}


def blocks(*layers):
    out = []
    for name, ffo, roe, basis in layers:
        b = D.layer_block(name, [co(i, name, ffo, roe, basis) for i in range(6)], set())
        b["model"] = PROPERTY
        out.append(b)
    return out


def test_property_layers_rank_on_ffo_share_not_roe():
    c = D.chain_table(blocks(("Residential landlords", 55.0, 10.0, "derived"), ("Healthcare property owners", 30.0, 2.0, "derived")))
    assert c["measure"] == "ffo_share" and c["highest"] == "Residential landlords" and c["lowest"] == "Healthcare property owners"
    assert c["line"].startswith("Median FFO as a share of revenue is highest in Residential landlords (55.5%)")
    assert "return on equity" not in c["line"]


def test_ffo_of_two_bases_is_never_ranked_together():
    # one layer's reported FFO against another's derived: no FFO ranking; the layers fall back to ROE
    c = D.chain_table(blocks(("Residential landlords", 55.0, 10.0, "reported"), ("Healthcare property owners", 30.0, 2.0, "derived")))
    assert c["measure"] == "roe" and "return on equity" in c["line"]


def test_layers_with_no_ffo_still_rank_on_roe():
    c = D.chain_table(blocks(("Regional lenders", None, 14.0, None), ("Housing finance", None, 9.0, None)))
    assert c["measure"] == "roe" and c["line"].startswith("Median return on equity is highest in Regional lenders")


def test_the_deck_names_the_measure_it_ranked_on():
    chain = {"highest": "A", "lowest": "B", "line": "x"}
    assert "FFO as a share of revenue" in deckkit_figures.compare_note(chain, "ffo_share")
    assert "return on equity" in deckkit_figures.compare_note(chain, "roe") and "EBITDA margin" in deckkit_figures.compare_note(chain, "ebitda")
    assert D.MEASURE_LABEL["ffo_share"] == "FFO / revenue"
