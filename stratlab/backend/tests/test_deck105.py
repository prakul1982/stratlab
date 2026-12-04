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
    assert D.POPULATION == 4 and 3 in D.POPULATION_RULE and 4 in D.POPULATION_RULE   # (changed on purpose, deck127: POPULATION 4)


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


def _co(sym, sales_a, sales_b, ya, yb, profit=(10, 12)):
    return {"symbol": sym, "years": [{"year": ya, "sales": sales_a, "profit": profit[0]}, {"year": yb, "sales": sales_b, "profit": profit[1]}]}


def test_aggregate_growth_reads_each_companys_own_latest_year_and_states_its_coverage():
    rows = [_co("A", 100, 110, "Dec 2024", "Dec 2025"), _co("B", 200, 240, "Jan 2025", "Jan 2026"), _co("C", 50, 60, "Mar 2025", "Mar 2026")]
    g = D.aggregate_growth(rows)["aggregate"]["revenue_1y"]
    assert g["n"] == 3 and g["cover"] == 100 and g["of"] == 3 and g["value"] == round((410 / 350 - 1) * 100, 1)
    # a theme whose growth covers under 70% of its revenue shows none: one big company with no prior year
    big = {"symbol": "BIG", "years": [{"year": "Dec 2025", "sales": 1000, "profit": 100}]}
    assert "revenue_1y" not in D.aggregate_growth(rows + [big])["aggregate"]


def test_every_registry_figure_prints_in_its_own_unit():
    from app import deck
    from app.intel.metric_registry import BY_ID
    for key, m in BY_ID.items():
        out = deck.metric_fmt(key)(24.9)
        if m.unit == "x":
            assert out.endswith("x") and "%" not in out, (key, out)           # P/FFO, P/B, solvency: a multiple, never a percentage
        elif m.unit == "pct":
            assert "%" in out, (key, out)
        elif m.unit == "chg":
            assert "%" in out and out[0] in "+−-", (key, out)
    assert deck.metric_fmt("p_ffo")(24.9) == "24.9x" or deck.metric_fmt("p_ffo")(24.9).startswith("24.9")


def _lay(name, e, n=6, model=None):
    return {"layer": name, "ebitda": e, "ebitda_n": n, "n": n, "official": False, "rest": False, "model": model, "adjacent": None, "scale": None}


def test_no_layer_stands_apart_only_when_every_five_company_layer_is_within_the_threshold():
    a, b = _lay("A", 20.0), _lay("B", 20.4)
    same = D.apart_line([a, b], [a, b], "ebitda", "EBITDA margins", "0.4")
    assert "no layer stands apart" in same and same.startswith("The median EBITDA margins of the 2 layers")
    c = {**_lay("API makers", 27.9), "adjacent": {"kind": "x"}, "why": "x"}
    line = D.apart_line([a, b], [a, b, c], "ebitda", "EBITDA margins", "0.4")
    assert "stands apart" not in line and "API makers" in line and "not compared" in line and "A, B" in line


def test_past_tense_only_description_is_no_member_but_a_present_one_is():
    from app.intel import theme_base as B
    assert B.not_operating("The company was previously engaged in the manufacture of cement and allied products.")
    assert B.not_operating("Erstwhile a cement maker, it formerly operated two plants in Gujarat.")
    assert not B.not_operating("The company, formerly engaged in trading, now manufactures cement.")
    assert not B.not_operating("Acme Cement Ltd, formerly known as Acme Ltd, manufactures cement.")


def test_a_layer_of_another_business_model_than_the_theme_is_adjacent():
    a = D.model_layer("Restaurants", "Foodservice distribution")
    assert a and a["where"] == "layer" and a["kind"] == "distribution businesses"
    assert D.model_layer("Software", "Ad-funded platforms")["kind"] == "advertising businesses"
    assert D.model_layer("Payments", "Payment networks") is None           # the theme's own name states it
    assert D.model_layer("Restaurants", "Quick-service chains") is None


def test_the_strongest_member_of_every_quadrant_is_drawn():
    from app import rotation as R
    rows = [{"x": 103, "y": 104, "quadrant": "leading", "core": False}, {"x": 101, "y": 101, "quadrant": "leading", "core": False},
            {"x": 95, "y": 96, "quadrant": "lagging", "core": True}]
    R.include_strongest(rows)
    assert [r["core"] for r in rows] == [True, False, True]


def test_a_by_layer_list_in_a_headline_is_one_part():
    from app import deck as DK
    t = "Median EBITDA margin by layer: Tour operators 5.5%; Hotels and resorts 27.9%. Capital differs, so they are not ranked."
    assert DK.headline_parts(t) == [t]
    assert DK.headline_parts("A is highest; B is lowest") == ["A is highest", "B is lowest"]
    assert DK.headline_parts("Median EBITDA margin by layer: A 5%; B 6%. Why; second") == ["Median EBITDA margin by layer: A 5%; B 6%. Why", "second"]


def test_a_column_empty_in_over_four_fifths_of_five_or_more_rows_is_dropped():
    from app import deck as DK
    head = ["Company", "A", "B"]
    rows = [[f"c{i}", "1%", "5%" if i == 0 else "n/a"] for i in range(6)]
    h, r, w, _ = DK.drop_empty(head, rows, [1, 1, 1])
    assert h == ["Company", "A"]
    rows[1][2] = rows[2][2] = "4%"                   # 3 of 6 filled: kept
    assert DK.drop_empty(head, rows, [1, 1, 1])[0] == head
    assert DK.drop_empty(head, rows[:3], [1, 1, 1])[0] == head          # fewer than five rows: only an all-empty column goes


def test_placeholder_and_theme_named_layers_are_no_layers():
    from app.intel import theme_base as B
    assert B.placeholder_layer("Unused layer", "Defence") and B.placeholder_layer("Layer 3")
    assert B.placeholder_layer("Pharmaceuticals", "Pharma") and B.placeholder_layer("Defence companies", "Defence")
    assert not B.placeholder_layer("API makers", "Pharma") and not B.placeholder_layer("Other pharma", "Pharma")
    m = {"value_chain": [{"layer": "Unused layer", "companies": []}, {"layer": "Pharmaceuticals", "companies": [{"ticker": "A", "cap": 1}]},
                         {"layer": "API makers", "companies": [{"ticker": "B"}]}]}
    out = B.without_placeholder_layers(m, "Pharma")
    names = [v["layer"] for v in out["value_chain"]]
    assert names[0] == "API makers" and len(names) == 2 and out["value_chain"][1]["companies"][0]["ticker"] == "A"


def test_a_weekly_median_over_a_membership_over_a_twentieth_off_is_another_population():
    keep, apart = D.same_population([{"d": "a", "pe": 1, "n": 40}, {"d": "b", "pe": 1, "n": 37}, {"d": "c", "pe": 1, "n": 39}, {"d": "d", "pe": 1}], 40)
    assert [p["d"] for p in apart] == ["b"] and len(keep) == 3


def test_off_layer_judges_support_by_meaning_acc123():
    """The owner's ten Admin placements are right; Garmin in Space launch and steel mills in Building materials stay flagged."""
    pad = " The company operates globally and reports in several segments across many customers and countries."
    cases = [
        ("Prime contractors", "Aerospace and defense", "Hindustan Aeronautics designs and builds military aircraft and helicopters for the armed forces." + pad, None, None),
        ("Warship builders", "Aerospace and defense", "A shipyard company that constructs vessels for the navy and commercial customers across India." + pad, ["Shipbuilding"], None),
        ("Rolling stock makers", "Industrial machinery", "Manufactures freight wagons, castings and engineering goods for the railways of the country." + pad, None, None),
        ("Rolling stock makers", "Industrial machinery", "A company in heavy engineering serving many industries and customers nationwide in the country." + pad, ["Railroads"], None),
        ("Video streaming", "Media", "Provides entertainment services with a paid membership to watch TV series and films on internet devices." + pad, None, None),
        ("Music rights owners", "Media", "A global music company with recorded music labels, artists and a publishing catalogue worldwide." + pad, None, None),
        ("Cardiac devices", "Medtech", "Develops products for structural heart disease and critical care monitoring, serving hospitals in many countries." + pad, None, None),
        ("Network security software", "Software", "A global cybersecurity provider offering firewalls and cloud-delivered threat prevention to enterprises." + pad, None, None),
        ("Ethnic wear brands", "Apparel", "Operates a portfolio of lifestyle labels selling clothing and accessories through stores and online in India." + pad, None, None),
        ("Surgical robotics", "Medtech", "A company in the healthcare sector selling products to hospitals and clinics in many countries worldwide." + pad, None, [{"name": "Robotic surgical systems"}]),
    ]
    for layer, theme, about, ind, segs in cases:
        assert D.off_layer(layer, theme, about, "", industry=ind, segments=segs) is None, (layer, about[:40])
    garmin = "Garmin Ltd. designs, develops, manufactures and distributes GPS-enabled products for fitness, outdoor, marine and aviation use." + pad
    assert D.off_layer("Launch services", "Space", garmin, "", industry=["Scientific & Technical Instruments"], segments=[{"name": "Fitness"}, {"name": "Outdoor"}])
    steel = "A steel producer making flat and long steel products, with blast furnaces and rolling mills serving many industries." + pad
    assert D.off_layer("Building materials", "Construction", steel, "", industry=["Steel"], segments=[{"name": "Steel"}])


def test_a_description_must_name_the_company_itself_acc123():
    from app.intel import theme_base as B, theme_routes as TR
    cebbco = "Commercial Engineers & Body Builders Company Ltd (CEBBCO) is primarily involved in the business of manufacturing metal fabrication comprising load bodies for commercial vehicles."
    assert B.names_stranger(cebbco, "Jupiter Wagons Limited")
    got, cut = TR.own_got("IN", "JWL", {"about": cebbco, "page": True, "at": "2026-11-01T00:00:00"}, "Jupiter Wagons Limited")
    assert cut and got["about"] == "" and got["other"].startswith("Commercial Engineers")
    # the company itself, its fuller or earlier names, and stated renames are its own
    assert not B.names_stranger(cebbco, "Commercial Engineers & Body Builders Co Ltd")
    assert not B.names_stranger("Jupiter Wagons Limited, formerly Commercial Engineers & Body Builders Company Ltd, makes rail wagons.", "Jupiter Wagons Limited")
    assert not B.names_stranger("Jindal Steel & Power Limited is a steel maker.", "Jindal Steel Limited")
    assert not B.names_stranger("Tata Consultancy Services Limited provides IT services.", "TCS Ltd")
    assert not B.names_stranger("Alphabet Inc. offers search and cloud.", "Alphabet Inc.")
    assert not B.names_stranger("Our company designs chips.", "Nvidia Corporation")
    assert not B.names_stranger("Dummy makes things.", "Other Ltd")


def test_admin_lists_descriptions_that_name_another_company_acc123(monkeypatch):
    import json
    from app import db, library_admin
    from app.intel import theme_routes
    cebbco = "Commercial Engineers & Body Builders Company Ltd (CEBBCO) is primarily involved in manufacturing load bodies for commercial vehicles."
    rows = {"theme:evidence:IN:JWL": json.dumps({"about": cebbco}),
            "theme:evidence:IN:TCS": json.dumps({"about": "Tata Consultancy Services Limited provides IT services."}),
            "theme:evidence:IN:NONE": json.dumps({"about": ""})}
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda prefix, page=1000: sorted((k, v) for k, v in rows.items() if k.startswith(prefix)))
    monkeypatch.setattr(theme_routes, "_index_name", lambda reg, sym: {"JWL": "Jupiter Wagons Limited", "TCS": "TCS Ltd"}.get(sym, ""))
    got = library_admin.description_strangers("IN")
    assert [r["symbol"] for r in got] == ["JWL"] and got[0]["names"].startswith("Commercial Engineers")


def test_the_strangers_check_is_an_admin_route_fix125(monkeypatch):
    """fix125: Admin → Library's "Check now" asks GET /admin/stored/description-strangers (admin only), for the market chosen."""
    import json
    from fastapi.testclient import TestClient
    from app import admin, db, main
    from app.intel import theme_routes
    cebbco = "Commercial Engineers & Body Builders Company Ltd (CEBBCO) makes load bodies for commercial vehicles."
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda prefix, page=1000: [(f"{prefix}JWL", json.dumps({"about": cebbco}))] if prefix.startswith("theme:evidence:IN:") else [])
    monkeypatch.setattr(theme_routes, "_index_name", lambda reg, sym: "Jupiter Wagons Limited")
    c = TestClient(main.app)
    assert c.get("/admin/stored/description-strangers").status_code in (401, 403)
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "ad", "_plan": "pro", "plan": "pro", "email": "owner@example.com"}
    try:
        got = c.get("/admin/stored/description-strangers?region=IN").json()
        assert got["n"] == 1 and got["rows"][0]["symbol"] == "JWL" and got["rows"][0]["names"].startswith("Commercial Engineers")
        assert c.get("/admin/stored/description-strangers?region=US").json() == {"rows": [], "n": 0}
    finally:
        main.app.dependency_overrides.pop(admin.admin_profile, None)
