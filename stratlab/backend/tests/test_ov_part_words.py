"""ov252: a part's own words name no company the part doesn't count (theme_engine/model/part_words), India and US."""
from app.theme_engine.model.part_words import held_items, of_counted

GOLD = ("These companies mine and sell gold, with the largest multi-mine gold producer alongside small exploration shells and a nuclear fuel supplier. They earn "
        "mainly from selling mined or processed metal and fuel at market prices; what sets this layer apart is the mix of one large gold producer with unrelated "
        "small and fuel-focused members.")
AIRPORTS = ("These companies develop and run airports and earn airline charges and commercial rentals, alongside other infrastructure and resource businesses. This "
            "layer is set apart by long airport concessions, and one member is a mining and trading conglomerate with airport interests.")


def test_a_company_the_part_does_not_count_is_not_described_in_it():
    assert of_counted(GOLD, {"AEM": "Agnico Eagle Mines Ltd Gold producer with operations in Canada", "NEM": "Newmont Corp Gold and silver ores"}, ["Centrus Energy"]) \
        == "These companies mine and sell gold."
    assert of_counted(AIRPORTS, {"GMRAIRPORT": "GMR Airports Ltd Airport & Airport services"}, ["Adani Enterprises"]) == (
        "These companies develop and run airports and earn airline charges and commercial rentals, alongside other infrastructure and resource businesses. "
        "This layer is set apart by long airport concessions.")


def test_the_same_words_stand_while_the_company_is_counted():
    both = {"AEM": "Agnico Eagle Mines Ltd Gold producer", "LEU": "Centrus Energy Corp supplier of nuclear fuel components"}
    assert of_counted(GOLD, both, []) == GOLD
    adani = {"ADANIENT": "Adani Enterprises Ltd Trading - Minerals mining services and trading"}
    assert of_counted(AIRPORTS, adani, []) == AIRPORTS


def test_a_company_is_known_by_its_name_too():
    t = "These firms make missiles and explosives. Most serve mining, with Bharat Dynamics the guided-weapons maker."
    assert of_counted(t, {"SOLARINDS": "Solar Industries explosives"}, ["Bharat Dynamics"]) == "These firms make missiles and explosives."
    assert of_counted(t, {"BDL": "Bharat Dynamics missiles"}, ["Solar Industries"]) == t


def test_words_on_the_business_are_left_alone():
    for t in ("They collect royalties, rent and fees, with a few also running some company stores.",
              "They earn from equipment sales and servicing, with a smaller share from reselling goods bought from other makers.",
              "Contracts are awarded mostly to one state-owned maker.", ""):
        assert of_counted(t, {"X": "Dominos Pizza Inc Eating places"}, ["Some Other"]) == t
    assert of_counted(GOLD, {}, ["Centrus Energy"]) == GOLD                       # nothing counted: nothing to hold it to


def test_the_model_carries_the_checked_words():
    from app.theme_engine.contracts import Company, LayerDef, Membership, MembershipDecision
    from app.theme_engine.model.build import build_model
    d = lambda s, role: MembershipDecision(symbol=s, role=role, layer_id="gold", confidence="high" if role == "core" else "low")        # noqa: E731
    mem = Membership(theme_id="gold", region="US", name="Gold miners", layers=[LayerDef(id="gold", name="Major gold producers", definition=GOLD)],
                     decisions=[d("AEM", "core"), d("LEU", "excluded")])
    comps = {"AEM": Company(symbol="AEM", region="US", name="Agnico Eagle Mines Ltd", industry_path=["Gold and silver ores"]),
             "LEU": Company(symbol="LEU", region="US", name="Centrus Energy Corp")}
    m = build_model(mem, comps, {}, "2026-12-30T00:00:00+00:00")
    assert m.layers[0].def_.definition == "These companies mine and sell gold." and mem.layers[0].definition == GOLD


def test_the_list_of_what_a_part_includes_names_no_kind_it_counts_none_of():
    gold = {"AEM": "Agnico Eagle Mines Ltd Gold producer", "NEM": "Newmont Corp Gold and silver ores"}
    assert held_items(["gold miners", "fuel suppliers", "dore bars"], gold) == ["gold miners", "dore bars"]
    assert held_items(["fuel suppliers"], {**gold, "LEU": "Centrus Energy supplier of nuclear fuel"}) == ["fuel suppliers"]
    assert held_items(["fuel suppliers"], {}) == ["fuel suppliers"]
