"""Lane m1-records (outside review of the live R32 decks): one set of records behind every count.
1. A materials or chemicals supplier to chip makers is never shown under an equipment layer (built from what live returned for US
   Semiconductors on 11 Nov 2026: tests/fixtures/themes_live/semis_us_r32.json).
Generic: the rules are the same for every theme and both markets."""
import json
import pathlib

from app.intel import theme_base as B
from app.intel import theme_check as C
from app.intel import theme_routes as T

LIVE = pathlib.Path(__file__).parent / "fixtures" / "themes_live"


# ---------- 1. the live Semiconductors map ----------
def live_semis():
    """(the map as it stood before the split, the kept placement, the companies' stored words): the map's own layers with the companies the
    kept placement left there, every company the split moved (and the "Other" group's) back in the official group it came from."""
    d = json.loads((LIVE / "semis_us_r32.json").read_text())
    own, rest, models, conf, words = [], [], {}, {}, dict(d["about"])
    for v in d["layers"]:
        stay = []
        for c in v["companies"]:
            words.setdefault(c["ticker"], c["what"])
            row = {k: c[k] for k in ("ticker", "name", "what", "industry", "cap", "basis")}
            if c["model"]:
                models[c["ticker"]], conf[c["ticker"]] = c["model"], c["model_confidence"]
            (rest if v.get("official") or v.get("by_model") or c.get("moved") else stay).append(row)
        if not v.get("official") and not v.get("by_model"):
            own.append({"layer": v["layer"], "description": v["description"], "companies": stay})
    m = {"sector": "Semiconductors", "value_chain": own + [{"layer": "Semiconductors & Related Devices", "official": True, "basis": "industry",
                                                            "companies": rest}]}
    kept = {"assign": {c["ticker"]: {"layer": "", "by": "ai"} for c in rest}, "models": models, "model_confidence": conf}
    return d, m, kept, words


def placed_live():
    d, m, kept, words = live_semis()
    out, got = B.place_rest(m, "Semiconductors", lambda s: words.get(s) or "", ask=None, kept=kept)
    return d, out["value_chain"], got


def test_live_kept_the_materials_supplier_as_a_maker_under_equipment():
    """What live returned: Qnity ("a major provider of materials for the semiconductor manufacturing and electronics industries") with the
    model "manufacturing", moved by the split into "Semiconductor equipment" with eight more makers the map never placed there."""
    d = json.loads((LIVE / "semis_us_r32.json").read_text())
    eq = next(v for v in d["layers"] if v["layer"] == "Semiconductor equipment")
    q = next(c for c in eq["companies"] if c["ticker"] == "Q")
    assert q["model"] == "manufacturing" and q["moved"] and "provider of materials for the semiconductor" in q["what"]
    assert {c["ticker"] for c in eq["companies"] if c.get("moved")} >= {"Q", "QRVO", "IPGP", "VIAV", "NLST"}


def test_a_chip_materials_supplier_is_never_under_an_equipment_layer_on_the_live_map():
    d, vc, got = placed_live()
    where = {c["ticker"]: v["layer"] for v in vc for c in v["companies"]}
    row = {c["ticker"]: c for v in vc for c in v["companies"]}
    for s in ("Q", "ENTG"):                    # Qnity (kept as a maker) and Entegris (kept with no model at all): both supply materials
        assert got["models"][s] == "components" and row[s]["model"] == "components" and row[s]["model_confidence"] == "medium", s
        assert "equipment" not in where[s].lower(), (s, where[s])
    assert where["Q"] == where["ENTG"] and ("equipment" not in where["Q"].lower())
    assert where["Q"] in (C.MODELS["components"][1], "Other semiconductor companies")     # ingredient makers, or with the unplaced: never equipment
    # the equipment layer holds only the companies the map and its placement put there: none the split moved
    eq = next(v for v in vc if v["layer"] == "Semiconductor equipment")
    before = next(v for v in d["layers"] if v["layer"] == "Semiconductor equipment")
    assert {c["ticker"] for c in eq["companies"]} == {c["ticker"] for c in before["companies"] if not c.get("moved")}
    assert not any(c.get("moved") for c in eq["companies"])


def test_makers_the_map_placed_nowhere_stay_a_layer_of_their_own_beside_two_layers_of_makers():
    """The map keeps "Semiconductor equipment" and "Foundry and memory manufacturing" apart by what they make; how Qorvo or IPG Photonics
    earn doesn't say which of the two they belong to, so they are a layer named by how they earn, and each line says the three earn alike."""
    _, vc, _ = placed_live()
    made = next(v for v in vc if v["layer"] == C.MODELS["manufacturing"][1])
    assert made.get("by_model") and {"QRVO", "IPGP", "VIAV", "KOPN"} <= {c["ticker"] for c in made["companies"]}
    assert set(made["model"]["same_as"]) == {"Semiconductor equipment", "Foundry and memory manufacturing"}
    fab = next(v for v in vc if v["layer"] == "Fabless chip design")              # one layer has the designers' model: they still join it
    assert fab["model"]["id"] == "fabless" and not any(v["layer"] == C.MODELS["fabless"][1] for v in vc)


def test_a_chip_maker_whose_words_name_its_material_is_not_a_materials_supplier():
    d = json.loads((LIVE / "semis_us_r32.json").read_text())
    said = {c["ticker"]: c["what"] for v in d["layers"] for c in v["companies"]}
    assert "silicon carbide materials and devices" in said["WOLF"] and not C.chip_materials(said["WOLF"])        # live: Wolfspeed
    assert C.refine_model("manufacturing", C.model_evidence("Semiconductors & Related Devices", said["WOLF"])) == "manufacturing"
    assert C.chip_materials(said["ENTG"]) and C.chip_materials(d["about"]["Q"])
    assert not C.chip_materials("makes power chips on silicon carbide substrates for electric cars")
    _, vc, _ = placed_live()
    assert next(v["layer"] for v in vc for c in v["companies"] if c["ticker"] == "WOLF") == "Analog and power integrated device makers"


def test_no_materials_supplier_sits_under_an_equipment_layer_whatever_model_it_was_given():
    words = {"MAT": "supplies specialty chemicals and gases used in semiconductor manufacturing", "EQ0": "makes wafer fab equipment",
             "EQ1": "manufactures etch and deposition equipment", "EQ2": "builds lithography machines"}
    for given in ("manufacturing", "unknown", None):
        vc = [{"layer": "Chip equipment", "description": "Machines for fabs.",
               "companies": [{"ticker": s, "name": s, "what": w, "industry": "Semiconductors", "cap": 10} for s, w in words.items()]}]
        models = {"EQ0": "manufacturing", "EQ1": "manufacturing", "EQ2": "manufacturing", **({"MAT": given} if given else {})}
        ev = lambda s: C.model_evidence("Semiconductors", words[s])          # noqa: E731
        models, conf = B.refine_kept(models, {s: "high" for s in models}, ev, list(words))
        out = B.by_model(vc, models, "Semiconductors", confidence=conf, evidence_of=ev)
        where = {c["ticker"]: v["layer"] for v in out for c in v["companies"]}
        assert models["MAT"] == "components" and where["MAT"] != "Chip equipment", given
        assert where["EQ0"] == where["EQ1"] == where["EQ2"] == "Chip equipment"


def test_the_rules_version_moved_so_kept_checks_and_dives_are_worked_out_again_and_placements_carry():
    """The cause on live: the materials rule came in without a new rules version, so the check kept under the old one (and the theme library's
    read of it) was served as it stood. The version is part of every kept check's, library read's and dive's key."""
    assert B.RULES == 87 and T.PLACE_CARRY[87] == 86 and T.PLACE_CARRY[86] == 85 and T.PLACE_CARRY[85] == 84 and T.PLACE_CARRY[78] == 77 and T.PLACE_CARRY[77] == 76 and T.PLACE_CARRY[76] == 75 and T.PLACE_CARRY[75] == 74 and T.PLACE_CARRY[74] == 73 and T.PLACE_CARRY[73] == 72 and T.PLACE_CARRY[72] == 71 and T.PLACE_CARRY[71] == 70 and T.PLACE_CARRY[70] == 69 and T.PLACE_CARRY[69] == 68 and T.PLACE_CARRY[68] == 67 and T.PLACE_CARRY[67] == 66 and T.PLACE_CARRY[66] == 65 and T.PLACE_CARRY[65] == 64 and T.PLACE_CARRY[64] == 63 and T.PLACE_CARRY[63] == 62 and T.PLACE_CARRY[62] == 61 and T.PLACE_CARRY[61] == 60 and T.PLACE_CARRY[60] == 59 and T.PLACE_CARRY[59] == 58 and T.PLACE_CARRY[58] == 57 and T.PLACE_CARRY[57] == 56 and T.PLACE_CARRY[56] == 55 and T.PLACE_CARRY[55] == 54 and T.PLACE_CARRY[54] == 53 and T.PLACE_CARRY[53] == 52 and T.PLACE_CARRY[52] == 51 and T.PLACE_CARRY[51] == 50 and T.PLACE_CARRY[50] == 49 and T.PLACE_CARRY[49] == 48 and T.PLACE_CARRY[48] == 47 and T.PLACE_CARRY[47] == 46 and T.PLACE_CARRY[46] == 45 and T.PLACE_CARRY[45] == 44 and T.PLACE_CARRY[44] == 43 and T.PLACE_CARRY[43] == 42 and T.PLACE_CARRY[42] == 41 and T.PLACE_CARRY[41] == 40 and T.PLACE_CARRY[34] == 33 and T.PLACE_CARRY[35] == 34 and T.PLACE_CARRY[36] == 35 and T.PLACE_CARRY[37] == 36 and T.PLACE_CARRY[38] == 37 and T.PLACE_CARRY[39] == 38   # (changed on purpose, p0ac, 12 Dec: rules 87); (changed on purpose, depth184, 11 Dec: rules 86); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: rules 85); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); e89 (the owner's Alcoholic beverages deck, 25 Nov): RULES 80, PLACE_CARRY[80] = 79, EARLIER_MAX 35, dive text 52 (changed on purpose, e89); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): RULES 70, PLACE_CARRY[70] = 69, EARLIER_MAX 25, deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); r571 (R57.1): RULES 57, PLACE_CARRY[57] = 56 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); cl48 (R48): RULES 47, PLACE_CARRY[47] = 46, deck 58, dive text 18, primary-business validation and the coverage control (updated on purpose); cv47 (R47): RULES 46, PLACE_CARRY[46] = 45, filing titles are no words of a company's own, the AI's industry pick kept across rules changes (PICK_RULES); deck and dive text unchanged (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text stays 16), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose); lane s2-exact and lane s1-fit bumped RULES (updated on purpose); lane r2, lane r1, lane n2, q1 bumped RULES (updated on purpose)
    assert T.check_key("US", "Semiconductors", {"generated_at": 5})[-1] == B.RULES


# ---------- 2. one set of records behind every count of a layer ----------
import copy                                                                      # noqa: E402
import re                                                                        # noqa: E402

import pytest                                                                    # noqa: E402

from app.intel import theme_data as D                                            # noqa: E402
from tests.synth_structures_r27class import banks_in, it_in, structures as class_structures      # noqa: E402
from tests.synth_structures_r29 import structures as broad_structures            # noqa: E402


def _row(sym, **kw):
    return {"symbol": sym, "name": f"{sym} Inc", "status": "core", "revenue": 100.0, "ebitda": 20.0, "net": 10.0, "roce": 12.0, **kw}


def live_shaped_layer():
    """The live "Semiconductor equipment" layer's shape: 17 listed, two whose way of earning isn't shown, one with no figure at all, one
    whose net margin is left out of its median."""
    rows = [_row(f"IN{i}") for i in range(13)] + [_row("PART", one_off=True)]
    rows += [_row("KLIC", model_out="unknown"), _row("ICHR", model_out="unknown"),
             {"symbol": "ATEYY", "name": "Advantest Corp", "status": "core", "revenue": None, "ebitda": None, "net": None, "roce": None}]
    return D.layer_block("Semiconductor equipment", rows, set())


def test_every_count_of_the_live_shaped_layer_comes_from_its_rows_records():
    b = live_shaped_layer()
    assert (b["n"], b["listed"]) == (14, 17)                      # live said 15 in one table: the company with no figure counted
    assert D.layer_counts(b) == {"listed": 17, "n": 14, "out": {"way of earning not shown": 2, "no revenue figure": 1}}
    assert [c["symbol"] for c in b["companies"] if not c["calc"]["in"]] == ["KLIC", "ICHR", "ATEYY"]
    assert b["stats"]["ebitda"]["n"] == 14 and b["stats"]["net"]["n"] == 13          # each median is of the 14
    row = D.chain_table([b])["rows"][0]
    assert (row["n"], row["listed"]) == (14, 17) and deckkit_figures.companies_cell(row["n"], row["listed"]) == "14 of 17"
    cos = b["companies"]
    assert deckkit_figures.companies_cell(4, 4) == "4" and deckkit_figures.companies_cell(4, None) == "4"


def test_a_company_with_a_figure_but_no_revenue_stays_in_and_one_with_none_is_out():
    assert D.calc_record({"revenue": None, "roe": 11.0}) == {"in": True, "why": ""}                 # a lender's return with no revenue stored
    # (updated on purpose, ex49: a left-out record also carries its precise reason: kind, label, detail)
    assert D.calc_record({"revenue": None}) == {"in": False, "why": "no revenue figure", "kind": "no figure stored", "label": "no figure stored",
                                                "detail": "no revenue or other figure of it is stored"}
    assert D.calc_record({"revenue": 5, "status": "unverified", "model_out": "unknown"})["why"] == "not confirmed"
    assert D.calc_record({"revenue": 5, "model_out": "other"})["why"] == "other business"
    assert D.calc_record({"revenue": 5, "model_out": True})["why"] == "way of earning not shown"   # a dive kept before the reason was named
    # a row of a dive kept before the record is read the same way
    assert not D.in_calc({"revenue": 5, "model_out": "unknown"}) and D.in_calc({"revenue": 5})
    assert D.in_calc({"revenue": None, "calc": {"in": True, "why": ""}})                         # the kept record is the one read


STRUCTURES = list(class_structures()) + list(broad_structures())


def test_the_versions_moved_with_the_records():
    assert D.DIVE_TEXT == 70 and deckkit_versions.THEME_DECK_VERSION == 114          # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, depth184, 11 Dec: dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: dive text 67, deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck180: dive text 66); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); rel106 (changed on purpose, rel106 merging lane-deck105 and lane-ai117 together, 3 Dec: dive text 61, each lane bumped to 60); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); e90 (changed on purpose, the live R90 alcobev deck: dive text 53 so the kept dives carry the demerger and revenue-basis fixes); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e89 (the owner's Alcoholic beverages deck, 25 Nov): RULES 80, PLACE_CARRY[80] = 79, EARLIER_MAX 35, dive text 52 (changed on purpose, e89); e85 (LIVE21A, the R84 decks): deck 91, dive text 51 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): RULES 71 kept, deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); r571 (R57.1): RULES 57, PLACE_CARRY[57] = 56 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose); gl52 (R52): RULES 51, PLACE_CARRY[51] = 50, deck 62, dive text 22 (updated on purpose); rv51 (R51): RULES 50, PLACE_CARRY[50] = 49, deck 61, dive text 21 (updated on purpose); gl50 (R50): RULES 49, PLACE_CARRY[49] = 48, deck 60, dive text 20 (updated on purpose); ex49 (R49): RULES 48, PLACE_CARRY[48] = 47, deck 59, dive text 19, precise exclusion reasons, the business-model ranking rule (updated on purpose); vr48 (R48): figures reconciled with the year's lines before any is held, the comparison basis (updated on purpose); cl48 (R48): deck 58, dive text 18, the coverage flag row and who earns another way said in layer lines (updated on purpose); vf46 (R46): dive text 17, each checked figure's source record, net above EBITDA reconciled line by line (updated on purpose); tx2 (R45/R46): RULES 45, PLACE_CARRY[45] = 44, deck 57 (dive text 17 from vf46), the taxonomy regression guard and the screening populations (updated on purpose); c1 (R44): RULES 44, PLACE_CARRY[44] = 43, deck 56, dive text 16 (55 and 15 are R44.1's), classification coverage from evidence (updated on purpose); R44 (lane v1): deck 54, dive text 14, verification states (updated on purpose); R43.1: dive text 13 (updated on purpose); lane d1: RULES 43, PLACE_CARRY[43] = 42, deck 53, dive text 12 (the outside review of the live R41 decks, updated on purpose); lane t1: deck 52, dive text 11 (LIVE7A, updated on purpose); R41: deck 51, coloured cells measured bold (updated on purpose); lane s3-r40: RULES 42, deck 50, dive text 10 (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)


# ---------- 4. only layers of one way of earning are ranked together ----------
from tests.synth_structures_r27class import build                               # noqa: E402
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

RANKING = re.compile(r"\b(?:highest|lowest|fastest|slowest)\b", re.I)


def _mk(prefix, n, name, what, ind, model):
    return [(f"{prefix}{i}", f"{name} {i} Ltd", what, ind, model, (), "high") for i in range(n)]


def realty_live_shape():
    """The live R32 Real estate deck's layers: developers, contractors, landlords and lenders, each with enough companies to be ranked."""
    return build("IN", "Real estate", [
        ("Residential developers", "Sell homes.", _mk("DEV", 8, "Homecrest", "develops and sells residential apartments", "Residential, Commercial Projects",
                                                     "property_development")),
        ("Engineering and construction contracts", "Build for clients.", _mk("EPC", 7, "Buildco", "builds buildings under EPC contracts for clients",
                                                                              "Civil Construction", "construction")),
        ("Office and mall landlords", "Rent.", _mk("LSE", 6, "Mallhold", "owns malls and office space and earns rent on leases", "Realty", "property")),
        ("Home loan lenders", "Lend.", _mk("HFC", 6, "Homeloan", "provides home loans to salaried buyers", "Housing Finance Company", "lending")),
    ], [])


def utilities_live_shape():
    """The live R32 Utilities deck's layers: generators, a regulated network, and two layers of makers (equipment, cables)."""
    return build("IN", "Utilities", [
        ("Thermal and hydro generation", "Generate.", _mk("GEN", 7, "Voltgen", "generates electricity at its thermal plants and sells power", "Power Generation",
                                                           "power_generation")),
        ("Integrated power distribution", "Distribute.", _mk("DIS", 6, "Gridco", "distributes electricity over its network at regulated tariffs",
                                                              "Power Distribution", "regulated_utility")),
        ("Power and grid equipment makers", "Equipment.", _mk("HEQ", 8, "Transfo", "manufactures transformers and switchgear in its plants",
                                                               "Heavy Electrical Equipment", "manufacturing")),
        ("Cables and wires makers", "Cables.", _mk("CAB", 6, "Wirewell", "manufactures power cables and wires in its plants", "Cables - Electricals",
                                                    "manufacturing")),
    ], [])


def test_the_one_rule_is_behind_the_side_by_side_headline():
    rows = [{"layer": "A", "roce": 10.0, "n": 8, "k": 8, "model": {"family": "making"}, "basis": "full", "intensity": 1.0},
            {"layer": "B", "roce": 30.0, "n": 8, "k": 8, "model": {"family": "generation"}, "basis": "full", "intensity": 1.0},
            {"layer": "C", "roce": 20.0, "n": 8, "k": 8, "model": {"family": "making"}, "basis": "full", "intensity": 1.2}]
    kw = dict(of=lambda r: r["n"], model=lambda r: r["model"], basis=lambda r: r["basis"], intensity=lambda r: r["intensity"])
    top, among = D.rank_top(rows, lambda r: r["roce"], lambda r: r["k"], **kw)
    assert top["layer"] == "C" and [r["layer"] for r in among] == ["A", "C"]      # B earns another way: not ranked, though its figure is highest
    assert D.rank_top(rows[:2], lambda r: r["roce"], lambda r: r["k"], **kw) is None           # one of each family: nothing to rank
    few = [{**r, "k": 4} for r in rows]
    assert D.rank_top(few, lambda r: r["roce"], lambda r: r["k"], **kw) is None                 # under the headline floor of 5
    far = [rows[0], {**rows[2], "intensity": 9.0}]
    assert D.rank_top(far, lambda r: r["roce"], lambda r: r["k"], **kw) is None                 # unlike in asset intensity
    assert D.rank_pair(rows, lambda r: r["roce"], lambda r: r["k"], **kw) == (rows[2], rows[0])  # the pair's rule is the same one

