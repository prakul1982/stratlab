"""depth184: synthetic themes shaped like the owner's "Air conditioners (room ACs and cooling components) in India" of 11 Dec (a user-made
theme with no official industry of its own: the AI map's layers, the theme's "Other" group holding a large aluminium maker with no words of
its own and an electrical-goods maker) and, to show the rules are general, a two-wheeler theme of the same shape (a large steel maker with no
words of its own in its "Other" group). Generic figures; the names are the theme's kinds of company, never tuned to a real company's numbers. The three depth184 fixes: a far-industry "Other" member with no words of its own out
of every figure (theme_data.industry_far), the description pass (must_consider.described_recall), layer names that keep the theme's acronym."""
import json

from app import db
from app.intel import must_consider as M
from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.test_theme1 import TODAY, facts

AC = "Air conditioners (room ACs and cooling components) in India"
TW = "Two-wheelers (motorcycles and scooters) in India"


def _c(sym, name, what="", industry="", basis="list", base=True, verified=True):
    return {"ticker": sym, "name": name, "what": what, "industry": industry, "base": base, "basis": basis, "verified": verified}


def ac_map(other_far=True):
    """The live shape: two map layers of their own, the "Other" group (official, "rest") with an aluminium maker (no words, the theme's own
    list) and an electrical-goods maker (its words say fast-moving electrical goods)."""
    other = [_c("HALCO", "Halco Metals Ltd", "", "Aluminium" if other_far else "Household Appliances"),
             _c("HAVL", "Havel Electricals Ltd", "Havel Electricals manufactures switchgear, cables, lighting and fans", "Consumer Electronics")]
    m = {"sector": AC, "summary": "Room air conditioner demand rises with heat and incomes; components such as compressors are largely imported.",
         "value_chain": [
             {"layer": "Contract manufacturers and component makers", "description": "They assemble ACs and make coils for brand owners.",
              "companies": [_c("AMBR", "Ambr Enterprises Ltd", "Ambr is a manufacturer of room air conditioners and their components for brand owners",
                               "Household Appliances"),
                            _c("EPAK", "Epak Durable Ltd", "Epak Durable designs and manufactures room air conditioners and small appliances",
                               "Household Appliances"),
                            _c("PGEL", "Pgel Electroplast Ltd", "Pgel makes room air conditioners, washing machines and plastic moulded parts",
                               "Consumer Electronics")]},
             {"layer": "Branded consumer AC sellers", "description": "They sell branded room ACs through dealers.",
              "companies": [_c("VOLT", "Volt Cooling Ltd", "Volt Cooling is engaged in the business of air conditioning, refrigeration and "
                                                           "electro-mechanical projects", "Household Appliances"),
                            _c("BSTR", "Bstar Ltd", "Bstar manufactures air conditioners, commercial refrigeration and central HVAC systems",
                               "Household Appliances")]},
             {"layer": "Other air conditioner companies", "description": "", "official": True, "basis": "rest", "companies": other}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "placed": 7, "total": 7, "base": 7, "named": 7, "added": 0, "confirmed": 0,
                        "industries": [], "industries_by": "ai"}}
    sizes = {"HALCO": (275000, 204000, ("Metals & Mining", "Aluminium") if other_far else ("Consumer Durables", "Household Appliances")),
             "HAVL": (22500, 69000, ("Consumer Durables", "Consumer Electronics")),
             "VOLT": (14200, 40800, ("Consumer Durables", "Household Appliances")), "BSTR": (12400, 36000, ("Consumer Durables", "Household Appliances")),
             "AMBR": (12100, 24000, ("Consumer Durables", "Household Appliances")), "PGEL": (5300, 15900, ("Consumer Durables", "Consumer Electronics")),
             "EPAK": (1900, 1400, ("Consumer Durables", "Household Appliances"))}
    f = {}
    for v in m["value_chain"]:
        for c in v["companies"]:
            rev, cap, ind = sizes[c["ticker"]]
            sales = [round(rev * k) for k in (0.7, 0.8, 0.9, 1.0)]
            f[c["ticker"]] = facts(c["ticker"], c["name"], sales, [9, 9, 8, 8], [round(s * 0.04) for s in sales], cap=cap, pe=40.0, industry=ind)
    return m, f


def tw_map():
    """The same shape in another product-led theme: a steel maker with no words of its own in "Other two-wheeler companies"."""
    m = {"sector": TW, "summary": "Motorcycles and scooters sold through dealers.",
         "value_chain": [
             {"layer": "Motorcycle and scooter makers", "description": "They make and sell two-wheelers.",
              "companies": [_c(f"TWM{i}", f"Moto {i} Ltd", f"Moto {i} manufactures motorcycles and scooters", "2/3 Wheelers") for i in range(3)]},
             {"layer": "Two-wheeler component makers", "description": "They make parts for two-wheeler makers.",
              "companies": [_c(f"TWC{i}", f"Part {i} Ltd", f"Part {i} makes brakes and suspension for two-wheelers", "Auto Components & Equipments")
                            for i in range(3)]},
             {"layer": "Other two-wheeler companies", "description": "", "official": True, "basis": "rest",
              "companies": [_c("STEL", "Stel Steel Ltd", "", "Iron & Steel")]}],
         "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 1.0,
         "placements": {"checked": True, "pending": 0, "placed": 7, "total": 7, "base": 7, "named": 7, "added": 0, "confirmed": 0,
                        "industries": [], "industries_by": "ai"}}
    f = {}
    for k, v in enumerate(m["value_chain"]):
        for i, c in enumerate(v["companies"]):
            rev = 150000 if c["ticker"] == "STEL" else 9000 - 1000 * i - 3000 * k
            ind = ("Metals & Mining", "Iron & Steel") if c["ticker"] == "STEL" else ("Automobile", c["industry"])
            sales = [round(rev * x) for x in (0.7, 0.8, 0.9, 1.0)]
            f[c["ticker"]] = facts(c["ticker"], c["name"], sales, [11, 11, 12, 12], [round(s * 0.06) for s in sales], cap=rev * 2, pe=30.0,
                                   industry=ind)
    return m, f


# ---------- tests ----------
def _built(m, f):
    return D.build("IN", m["sector"], m, D.Sources(TODAY, facts=f.get, index_rows=lambda: []))


def _rows(out):
    return {c["symbol"]: (L, c) for L in out["layers"] for c in L["companies"]}


def _chain(out):
    return {r["layer"]: r for r in out["chain"]["rows"]}


# item 1: a far-industry "Other" member with no words of its own is listed, in no figure, with its reason
def test_an_aluminium_maker_with_no_words_is_listed_in_other_and_out_of_every_total():
    m, f = ac_map()
    out = _built(m, f)
    rows = _rows(out)
    L, halco = rows["HALCO"]
    assert L["layer"] == "Other air conditioner companies" and halco["far_other"] is True
    assert halco["theme"]["status"] == "unverified" and halco["calc"]["in"] is False
    assert "Aluminium" in halco["theme"]["unchecked"] and "in no figure, median, total or ranking" in halco["theme"]["unchecked"]
    assert "far from the theme's work" in halco["calc"]["detail"]
    # the electrical-goods maker with words of its own stays in the figures; the "Other" group's revenue is its alone
    assert rows["HAVL"][1]["calc"]["in"] is True and not rows["HAVL"][1].get("far_other")
    other = _chain(out)["Other air conditioner companies"]
    assert other["n"] == 1 and other["revenue"] == 22500.0
    assert out["membership"] == {"placed": 7, "confirmed": 6, "not_confirmed": 1}
    assert all(r["revenue"] < 275000 for r in out["chain"]["rows"] if r.get("revenue"))


def test_a_steel_maker_with_no_words_in_a_two_wheeler_theme_is_out_of_every_total():
    m, f = tw_map()
    rows = _rows(_built(m, f))
    assert rows["STEL"][1]["far_other"] is True and rows["STEL"][1]["calc"]["in"] is False
    assert "Iron & Steel" in rows["STEL"][1]["theme"]["unchecked"]
    assert all(rows[f"TW{k}{i}"][1]["calc"]["in"] for k in "MC" for i in range(3))


def test_an_other_member_of_a_kin_industry_is_never_taken_out_for_having_no_words():
    m, f = ac_map(other_far=False)          # the same company of the members' own official industry
    rows = _rows(_built(m, f))
    assert not rows["HALCO"][1].get("far_other") and "far from the theme's work" not in (rows["HALCO"][1]["theme"].get("unchecked") or "")


def test_industry_far_reads_the_theme_the_layers_and_the_kin_industries():
    names = ["Branded consumer AC sellers", "Contract manufacturers and component makers"]
    kin = [("Consumer Durables", "Household Appliances"), ("Consumer Durables", "Consumer Electronics")]
    assert D.industry_far(("Metals & Mining", "Aluminium"), AC, names, kin) is True
    assert D.industry_far(("Consumer Durables", "Household Appliances"), AC, names, kin) is False       # a kin industry
    assert D.industry_far(("Capital Goods", "Air Conditioning Equipment"), AC, names, kin) is False      # says the theme's words
    assert D.industry_far("", AC, names, kin) is False and D.industry_far(None, AC, names, kin) is False  # missing data removes none
    assert "Aluminium" in D.far_other_why(("Metals & Mining", "Aluminium"))


# item 2: listed companies whose stored description names the theme's product are recalled as candidates
_POOL = [("LGEIL", "LG Electronics India", "LG Electronics India manufactures and sells home appliances including air conditioners, "
          "refrigerators and televisions", 100000),
         ("JCHAC", "Hitachi Air Conditioning India", "The company makes room ACs and VRF systems", 5000),
         ("MOTR", "Motor Co", "Motor Co makes AC motors and drives", 9000),
         ("HAIR", "Hair Co", "Hair Co makes shampoos and hair conditioners", 8000)]


def test_a_description_that_names_air_conditioners_is_recalled_largest_first():
    got = M.described_recall(AC, _POOL, ["Branded consumer AC sellers"])
    assert [x["symbol"] for x in got] == ["LGEIL", "JCHAC"]
    assert got[0]["why"] == "its own stored description names “Air conditioners”" and got[1]["phrase"] == "room ACs"


def test_the_two_wheeler_theme_recalls_a_scooter_maker_and_not_a_steel_maker():
    pool = [("SCO", "Scoot Ltd", "Scoot Ltd designs and sells electric scooters", 3000),
            ("STL", "Steel Ltd", "Steel Ltd makes hot rolled coils for automobiles", 90000)]
    assert [x["symbol"] for x in M.described_recall(TW, pool, ["Motorcycle and scooter makers"])] == ["SCO"]


def test_the_description_pass_takes_at_most_its_limit_a_run():
    pool = [(f"S{i}", f"S{i}", "makes room air conditioners", 1000 - i) for i in range(40)]
    got = M.described_recall(AC, pool)
    assert len(got) == M.DESCRIBED_MAX == 25 and got[0]["symbol"] == "S0"


def test_with_must_adds_the_recalled_company_to_the_map_as_a_candidate():
    m, _ = ac_map()
    out = M.with_must("IN", AC, json.loads(json.dumps(m)), set(), None, _POOL)
    added = [c for v in out["value_chain"] for c in v["companies"] if c.get("must")]
    assert {c["ticker"] for c in added} == {"LGEIL", "JCHAC"}
    assert all(v["official"] for v in out["value_chain"] if any(c.get("must") for c in v["companies"]))


def test_the_description_pool_reads_stored_descriptions_of_listed_companies_only(monkeypatch):
    store = {"theme:evidence:IN:LGEIL": json.dumps({"about": _POOL[0][2]}), "theme:evidence:IN:GONE": json.dumps({"about": "makes ACs"}),
             "theme:evidence:US:NONE": json.dumps({"about": "makes air conditioners"})}
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda pre, page=1000: [(k, v) for k, v in store.items() if k.startswith(pre)])
    rows = [{"symbol": "LGEIL", "name": "LG Electronics India", "market_cap": 100000}, {"symbol": "NONE", "name": "No description"}]
    got = list(M.described_pool("IN", rows))
    assert [(s, n, c) for s, n, _a, c in got] == [("LGEIL", "LG Electronics India", 100000)]
    assert M.described_recall(AC, got)[0]["symbol"] == "LGEIL"


# item 3: a layer name with an acronym the theme's name spells out keeps it
def test_layer_names_keep_the_theme_s_acronym():
    for mk, theme in ((ac_map, AC), (tw_map, TW)):
        m, f = mk()
        vc = [{**v, "companies": [{**c, "cap": f[c["ticker"]]["market_cap"]} for c in v["companies"]]} for v in m["value_chain"]]
        assert [v["layer"] for v in B.truthful_layers(vc, {}, None, theme)[0]] == [v["layer"] for v in m["value_chain"]]
    m, _ = ac_map()
    assert [L["layer"] for L in _built(*ac_map())["layers"]] == [v["layer"] for v in m["value_chain"]]


def test_an_acronym_is_said_by_its_words_and_a_line_gives_the_theme_s_phrase_whole():
    assert B.name_acronyms("Branded consumer AC sellers", AC) == {"AC": ["air", "conditioners"]}
    assert B.name_acronyms("HVAC contractors", AC) == {}
    assert B.acronym_said("Branded consumer AC sellers", ["Volt is engaged in the business of air conditioning"], AC) is True
    assert B.acronym_said("Branded consumer AC sellers", ["Volt makes refrigerators"], AC) is False
    assert B.theme_phrase("Voltas is engaged in the business of air conditioning, refrigeration and electro-mechanical projects", AC) \
        == "air conditioning"
    assert B.theme_phrase("makes refrigerators", AC) == ""
