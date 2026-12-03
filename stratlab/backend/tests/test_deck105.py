"""deck105 (2 Dec): the owner's four decisions and the site review's headline rules."""
from app.intel import theme_data as D


def test_a_narrowed_theme_name_makes_opposite_named_layers_adjacent():
    a = D.narrowed_adjacent("Regional banks", "National and global banks")
    assert a and a["where"] == "layer" and a["kind"] == "national banks"
    for layer in ("Custody banks", "Money-centre banks", "Foreign banks in India"):
        assert D.narrowed_adjacent("Regional banks", layer), layer
    assert D.narrowed_adjacent("Regional banks", "Regional and national banks") is None      # states the narrowing word itself
    assert D.narrowed_adjacent("Regional banks", "Community lenders") is None
    assert D.narrowed_adjacent("Banks", "National banks") is None                              # an unnarrowed theme
    assert D.narrowed_adjacent("Regional banks", "Other companies") is None
    assert D.POPULATION == 3 and 3 in D.POPULATION_RULE


def test_a_supplier_layer_is_adjacent_in_a_farm_input_theme():
    k = "fertiliser and crop-protection makers"
    a = D.supplier_layer(k, "Specialty and industrial chemicals")
    assert a and a["kind"] == "specialty and industrial chemical makers" and a["where"] == "layer"
    assert D.supplier_layer(k, "Industrial gases")["kind"] == "industrial gas makers"
    assert D.supplier_layer(k, "Nitrogenous fertiliser makers") is None
    assert D.supplier_layer(k, "Agrochemical and crop-protection makers") is None
    assert D.supplier_layer("hospitals and care providers", "Chemicals") is None


def test_a_placement_whose_own_words_miss_the_layer_is_flagged():
    garmin = ("Garmin Ltd. designs, develops, manufactures, markets and distributes a diverse family of GPS-enabled products and applications "
              "for fitness, outdoor, marine and aviation use.")
    f = D.off_layer("Launch services", "Space", garmin)
    assert f and f["layer"] == "Launch services" and "launch" in f["detail"]
    rocket = "Rocket Lab designs launch vehicles and provides orbital launch services to satellite operators and government customers."
    assert D.off_layer("Launch services", "Space", rocket) is None
    assert D.off_layer("Hotels and resorts", "Airlines", "A study-abroad education company running programmes for students in many countries worldwide.")
    assert D.off_layer("Hotels and resorts", "Airlines", "Owns and operates hotels, resorts and lodging across several countries in the region.") is None
    assert D.off_layer("Other makers and services", "Space", garmin) is None            # a layer name with nothing specific is never judged
    assert D.off_layer("Launch services", "Space", "Short.") is None                    # no words of its own: never removed
    assert D.layer_other_out({"off_layer": f}, {"layer": "Launch services (larger)"})["out_why"] == "unfit"
    assert D.layer_other_out({"off_layer": f}, {"layer": "Satellites"}) == {}


def test_admin_library_lists_flagged_placements_with_the_theme_to_remap(monkeypatch):
    import pytest  # noqa: F401
    from app import computed, library_admin, main
    from app.intel import theme_library
    from tests import world as W
    from tests.fake_db import headers
    world = W.build(monkeypatch)
    try:
        computed.put(theme_library.KIND, ["IN", "space"], {"q": "space"}, label="Space", region="IN", meta={"q": "space", "aliases": []})
        computed.put(theme_library.DIVE, ["k1"], {"dive": {}}, label="Space", region="IN",
                     meta={"q": "space", "flagged": [{"symbol": "GRMN", "name": "Garmin", "layer": "Launch services", "why": "its words say none"}]})
        got = world["client"].get("/admin/stored", headers=headers("admin-token")).json()
        assert [x["symbol"] for x in got["flagged"]] == ["GRMN"]
        assert got["flagged"][0]["layer"] == "Launch services" and got["flagged"][0]["theme_id"] in {t["id"] for t in got["themes"]}
    finally:
        world["close"]()
