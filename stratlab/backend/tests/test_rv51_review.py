"""Lane rv51 (Release 51), the outside review of the live Release 49 decks (avg 9.07; Consumer retail US 8.8 -> 8.4, IT services 9.3 -> 9.1).

P0 Consumer retail (p.3, 9-11, 49-51): four ranked layers became two. "Online stock-holding retailers" was shown, not ranked, as "a different
   business model: platforms and marketplaces (the map's name for the layer)" and "Store retailers of home, auto and beauty goods" as "parts,
   component and ingredient makers": labels read from the map's earlier names for the layers ("Online marketplaces"; "Home improvement, auto
   parts and beauty"), not from the layers as the deck names and fills them. A layer's business model now comes from its own records
   (theme_check.layer_business, theme_data.named_fit); deck_check fails both reasons (biz label, biz making).
P0 IT services (p.4-5): Black Box Ltd was screened out ("own words describe other work") on its first sentence, which tells its history and
   names its former parent "Tata Telecom". A company of the theme's industries whose principal disclosed business fits the theme stays in
   it (theme_data.principal_business, membership). The 139 -> 132 fall of companies in informative layers: an answer asked for 2 new
   companies replaced the kept answer's layer names and its two extra layers (theme_base.with_earlier, theme_routes.kept_placement).
P1 a bank's other income in its own terms; "verified" apart from "arithmetic reproduced"; a layer's net median with its † companies.
P2 the companies added, removed or moved into "Other" since the previous version (deck.cohort_row).

The live inputs are tests/fixtures/themes_live/inputs_r49 (the owner's read-only placement inputs of 13 Nov; "earlier" in it.json is the
answer kept under rules 44, from the live Release 46 inputs). Every figure is synthetic."""
import copy
import json
import pathlib
import sys

import pytest

from app import computed
from app.intel import theme_base as B, theme_check as T, theme_data as D, theme_routes as TR
from tests import test_exact_replay as X
from tests.test_export import texts
from tests.test_r48_compare import chem
from tests.test_r48_reconcile import co

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import deck_check  # noqa: E402
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

LIVE = pathlib.Path(__file__).parent / "fixtures" / "themes_live" / "inputs_r49"
ONLINE, STORES = "Online stock-holding retailers", "Store retailers of home, auto and beauty goods"
# the live layers' median EBITDA margins on the R49 deck (p.3), each company's figure about its layer's
OPM = {"Off-price": 12.6, "Warehouse": 6.1, "Online": 1.3, "Store": 14.8, "Platforms": -2.8, "Apparel": 9.0}


def inputs(key: str) -> dict:
    d = json.loads((LIVE / f"{key}.json").read_text())
    return d.get("data", d)


def replay(d: dict, key: str, kept=None, ask=None) -> tuple[dict, dict]:
    origin = dict(X.RECOVERED["origin"].get(key) or {})
    for v in d["value_chain"]:
        for c in v["companies"]:
            if c.get("moved") and not c.get("placed") and c["ticker"] not in origin:
                origin[c["ticker"]] = "?" + c["ticker"]
    m = X.pre_map(d, origin, X.RECOVERED["description"].get(key))
    kept = d["kept"] if kept is None else kept
    return B.place_rest(m, d["theme"], lambda s: d["evidence"].get(s), ask=ask, kept=kept, facts_of=lambda s: d["facts"].get(s) or {},
                        carried=d["kept_version"] != B.RULES, previous=d.get("previous") or {})


def test_a_business_model_is_kept_only_where_the_layer_s_own_name_or_definition_states_it():
    lb = T.layer_business
    # the same layer: its own name states it (Chemicals' custom synthesis layer, a contract maker's model beside makers of their own products)
    assert lb("contract_manufacturing", "Custom synthesis manufacturers", family="making") == ("contract_manufacturing", "name")
    assert lb("contract_manufacturing", "Custom synthesis and agrochemicals", family="making") == ("contract_manufacturing", "name")
    # a map label for a renamed layer: used only when the layer's own description states the same model
    assert lb("platform", "Commission marketplaces", was="Online marketplaces",
              description="These platforms earn commissions and listing fees from third-party sellers.", family="resale")[0] == "platform"
    assert lb("platform", ONLINE, was="Online marketplaces", description="They sell goods they buy and hold.", family="resale") == ("", "")
    # a making model is never a seller's or a service firm's, whatever its name names (auto parts are what the store sells)
    assert lb("components", "Home improvement, auto parts and beauty", family="resale") == ("", "")
    assert lb("contract_manufacturing", "Custom synthesis services", family="services") == ("", "")
    # a name stating another way of earning contradicts it; an unknown model is nothing
    assert lb("platform", "Online retailers and marketplaces", family="resale") == ("", "")
    assert lb("unknown", "Anything") == ("", "")


# the live R49 Consumer retail deck, p.3 and p.9 (pdftotext -layout), and the live R49 Chemicals deck's reason
LIVE_RETAIL = """Among the 2 layers with at least 5 companies with the figure and one kind of business, median EBITDA margin is highest
in Off-price, dollar and discount store chains (12.6%) and lowest in Warehouse clubs and mass merchants (6.1%), a gap
of 6.5 points; among the map's layers, the "Other" group left out. Shown, not ranked: Online stock-holding retailers
(1.3%), a different business model: platforms and marketplaces (the map's name for the layer); Store retailers of home,
auto and beauty goods (14.8%), a different business model: parts, component and ingredient makers (the map's name for
the layer); Platforms and marketplaces (−2.8%), fewer than 5 companies with the figure."""
LIVE_CHEM = ("Shown, not ranked: Custom synthesis and agrochemicals (21.0%), a different business model: contract manufacturing (the map's name "
             "for the layer); Specialty ingredients (14.0%), fewer than 5 companies with the figure.")


def test_deck_check_fails_a_business_model_the_layer_s_own_records_do_not_state():
    """Fails before: deck_check had no "biz label" or "biz making" column, and the live R49 retail deck passed every column but other>40%."""
    got = deck_check.check_text(LIVE_RETAIL)
    assert got["counts"]["biz label"] == 2 and got["counts"]["biz making"] == 1
    assert any("Store retailers of home, auto and beauty goods: parts, component and ingredient makers" in x["text"]
               for x in got["findings"] if x["kind"] == "biz making")
    assert deck_check.check_text(LIVE_CHEM)["counts"]["biz label"] == 0           # a custom synthesis layer's own name states contract making
    assert deck_check.failed(got) and "biz label" in deck_check.FAIL and "biz making" in deck_check.FAIL


# ---------- P0 IT services: a principal business that fits keeps a company in the theme ----------
def test_black_box_stays_in_the_it_theme_on_its_principal_business():
    """Fails before: membership read only its first sentence ("incorporated in 1986 by Tata Telecom Pvt. Ltd. to manufacture
    telecommunication equipment") and screened it out as other work."""
    d = inputs("it")
    words = D.theme_words(d, d["theme"])
    bbox = next(c for v in d["value_chain"] for c in v["companies"] if c["ticker"] == "BBOX")
    about = d["evidence"]["BBOX"]
    assert D.membership(bbox, words, principal=False) == "unverified"                                  # the check as it was
    assert D.membership(bbox, words, about, d["facts"]["BBOX"].get("segments")) == "core"
    where, said = D.principal_business(bbox, about)
    assert where == "description" and said.startswith("Over the years, AGC evolved into an information and communication (ICT) solutions provider")
    # its largest reported segment, where one is stored, is its principal business
    assert D.principal_business(bbox, about, [{"name": "System integration", "share_pct": 70.0}, {"name": "Other", "share_pct": 30.0}]) == \
        ("segment", "System integration")
    # a stem-cell clinic network filed under retail stays screened out: its principal business is other work
    r = inputs("retail")
    rmtg = next(c for v in r["value_chain"] for c in v["companies"] if c["ticker"] == "RMTG")
    assert D.membership(rmtg, D.theme_words(r, r["theme"]), r["evidence"]["RMTG"], []) == "unverified"


def test_black_box_s_theme_record_says_why_it_stays():
    d = inputs("it")
    bbox = next(c for v in d["value_chain"] for c in v["companies"] if c["ticker"] == "BBOX")
    m = {"sector": d["theme"], "value_chain": d["value_chain"], "sub_themes": [], "placements": d["placements"]}
    f = {"BBOX": co("BBOX", "Black Box Ltd", 6322.0, 9.0, 215.0)}
    dive = D.build("IN", d["theme"], m, D.Sources(__import__("datetime").date(2026, 11, 13), facts=f.get, about=d["evidence"].get))
    row = next(c for b in dive["layers"] for c in b["companies"] if c["symbol"] == "BBOX")
    assert row["status"] == "core" and row["theme"]["in"]
    assert row["theme"]["why"].endswith("its own words name other work, but its principal business (the first sentence of its description that "
                                        "says what it does now) fits the theme, so it stays in the theme")


def test_a_description_s_history_and_other_companies_names_are_not_its_business():
    s = D.business_sentence
    assert s("AGC Networks Ltd. (AGC), incorporated in 1986 by Tata Telecom Pvt. Ltd. to manufacture telecommunication equipment.") == ""
    assert s("Incorporated in 2011, GVP Infotech Ltd is in the business of IT Services.") == \
        "Incorporated in 2011, another company is in the business of IT Services."
    assert s("It is currently held by Essar Telecom Ltd. Over the years, it evolved into a solutions provider.") == \
        "Over the years, it evolved into a solutions provider."
    assert s("The Company was established in 1981.") == ""


# ---------- P0 IT services: 139 -> 132 in informative layers ----------
def fake_answer(rename_to: str):
    """The live R49 answer: COFORGE and MPHASIS into "Digital engineering and consulting projects", that layer renamed, no extra layer."""
    def ask(system, text):
        if system != T.PLACE_SYSTEM2:
            return {}
        pay = json.loads(text.split("\n", 1)[1])
        lid = next(k for k, x in pay["layers"].items() if x["name"] == "Digital engineering and consulting projects")
        return {"place": [{"symbol": s_, "layer": lid} for s_ in ("COFORGE", "MPHASIS") if any(c["symbol"] == s_ for c in pay["companies"])],
                "rename": [{"layer": lid, "name": rename_to, "description": "These firms sell project-based software and cloud work."}], "extra": []}
    return ask


def test_an_answer_for_two_new_companies_keeps_the_kept_answer_s_extra_layers_and_names():
    """Fails before: the answer's rename and its empty extra list replaced the kept answer's, and the 17 companies of the two extra layers
    left them (139 -> 132 companies in informative layers on the live IT services deck)."""
    d = inputs("it")
    early = d["earlier"]
    kept = {**copy.deepcopy(d["kept"]), "assign": early["assign"], "rename": early["rename"], "extra": early["extra"]}      # the R46 answer
    assert "COFORGE" not in kept["assign"] and len(kept["extra"]) == 2
    out, got = replay(d, "it", kept=kept, ask=fake_answer("Mid-tier digital engineering and cloud services"))
    assert got["assign"]["COFORGE"]["layer"] == "Digital engineering and consulting projects"
    assert [x["name"] for x in got["extra"]] == ["IT infrastructure, cloud and systems integration", "Healthcare and digital business process services"]
    assert got["rename"]["Software product licences and platforms"]["name"] == "Software products and SaaS platforms"
    assert got["rename"]["Digital engineering and consulting projects"]["name"] == "Mid-tier digital engineering and cloud services"
    lay = {c["ticker"]: v["layer"] for v in out["value_chain"] for c in v["companies"]}
    assert lay["BBOX"] == "IT infrastructure, cloud and systems integration" and lay["SAGILITY"] == "Healthcare and digital business process services"
    assert sum(1 for v in out["value_chain"] if not v.get("official") for _ in v["companies"]) >= 139


def test_the_live_r49_it_inputs_with_the_earlier_answer_place_as_the_r48_deck_did():
    """The exact replay of the live R49 placement inputs: 132 of 252 in informative layers as kept; with the earlier answer's names and extra
    layers (what kept_placement now joins to it) 140, every company of R48's 139 in its R48 layer (a rename aside) and GVP Infotech, whose
    description is newly kept, in a layer too."""
    d = inputs("it")
    out, _ = replay(d, "it")
    inf = lambda o: {c["ticker"] for v in o["value_chain"] if not v.get("official") for c in v["companies"]}          # noqa: E731
    assert len(inf(out)) == 132
    early = d["earlier"]
    out2, _ = replay(d, "it", kept=B.with_earlier(d["kept"], early))
    assert len(inf(out2)) == 140 and inf(out) < inf(out2)
    back = {"BBOX", "BLSE", "GENESYS", "IKS", "IVALUE", "ORIENTTECH", "PROTEAN", "SAGILITY"}
    assert back <= inf(out2) and not back & inf(out)


def test_kept_placement_joins_the_nearest_earlier_answer_of_the_same_map(monkeypatch):
    early = {"assign": {"A": {"layer": "L", "by": "ai"}}, "rename": {"L": {"name": "Old name"}}, "extra": [{"name": "Extra", "symbols": ["X", "Y"]}]}
    newer = {"assign": {"A": {"layer": "L", "by": "ai"}, "B": {"layer": "L", "by": "ai"}}, "rename": {"M": {"name": "New name"}}, "extra": []}
    store = {TR.PLACE_CARRY[B.RULES]: newer, 44: early}
    seen = []

    def get(kind, key):
        seen.append(key[-1])
        return {"value": store[key[-1]]} if key[-1] in store else None
    monkeypatch.setattr(computed, "get", get)
    kept, version = TR.kept_placement("IN", "IT services", {"generated_at": 1.0})
    assert version == TR.PLACE_CARRY[B.RULES]
    assert kept["extra"] == early["extra"] and kept["rename"] == {"M": {"name": "New name"}, "L": {"name": "Old name"}}
    assert set(kept["assign"]) == {"A", "B"}
    # gl52 (R52, updated on purpose): the walk reads every carried version within EARLIER_MAX (the live IT answer that had lost the extra
    # layers was the nearest one), never one twice
    assert 44 in seen and len(seen) == len(set(seen)) and len(seen) <= 2 + TR.EARLIER_MAX
    # with no earlier answer, the walk stops after EARLIER_MAX versions
    store.pop(44)
    seen.clear()
    TR.kept_placement("IN", "IT services", {"generated_at": 1.0})
    assert len(seen) <= 2 + TR.EARLIER_MAX


def test_versions():
    assert B.RULES == 87 and TR.PLACE_CARRY[87] == 86 and TR.PLACE_CARRY[86] == 85 and TR.PLACE_CARRY[85] == 84 and TR.PLACE_CARRY[78] == 77 and TR.PLACE_CARRY[77] == 76 and TR.PLACE_CARRY[76] == 75 and TR.PLACE_CARRY[75] == 74 and TR.PLACE_CARRY[74] == 73 and TR.PLACE_CARRY[73] == 72 and TR.PLACE_CARRY[72] == 71 and TR.PLACE_CARRY[71] == 70 and TR.PLACE_CARRY[70] == 69 and TR.PLACE_CARRY[69] == 68 and TR.PLACE_CARRY[68] == 67 and TR.PLACE_CARRY[67] == 66 and TR.PLACE_CARRY[66] == 65 and TR.PLACE_CARRY[65] == 64 and TR.PLACE_CARRY[64] == 63 and TR.PLACE_CARRY[63] == 62 and TR.PLACE_CARRY[62] == 61 and TR.PLACE_CARRY[61] == 60 and TR.PLACE_CARRY[60] == 59 and TR.PLACE_CARRY[59] == 58 and TR.PLACE_CARRY[58] == 57 and TR.PLACE_CARRY[57] == 56 and TR.PLACE_CARRY[56] == 55 and TR.PLACE_CARRY[55] == 54 and TR.PLACE_CARRY[54] == 53 and TR.PLACE_CARRY[53] == 52 and TR.PLACE_CARRY[52] == 51 and TR.PLACE_CARRY[51] == 50 and TR.PLACE_CARRY[50] == 49 and deckkit_versions.THEME_DECK_VERSION == 114 and D.DIVE_TEXT == 70          # (changed on purpose, fix188, 12 Dec: dive text 70: companies recalled on a word of their description, layers of financiers or of the theme's suppliers and other-principal members out of the core figures); (changed on purpose, fix187, 12 Dec: dive text 69: a layer's line says no cause the figures don't show); (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, p0ac, 12 Dec: rules 87); (changed on purpose, depth184, 11 Dec: rules 86, dive text 68); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: rules 85, dive text 67, deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck180: dive text 66); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck127: rules 81, dive text 64, deck 103, 4 Dec); rel106 (changed on purpose, rel106 merging lane-deck105 and lane-ai117 together, 3 Dec: dive text 61, each lane bumped to 60); (changed on purpose, deck105: dive text 60, deck 100, 3 Dec); rel104 (changed on purpose, rel104 merging lane-deck101 and lane-data100 together, 2 Dec: dive text 59, deck 99, each above Release 103's 57/97); deck101 (changed on purpose, every live R99 deck read again 27 Nov: dive text 58, deck 98, Release 102 taking deck 97); data100 (changed on purpose, company data wrong at the source, 27 Nov: dive text 58, deck 97); conv101 (changed on purpose: deck 97, every page's footer names the site and the theme's public page); deck99 (changed on purpose, the deck96 audit's open items, 27 Nov: dive text 57, deck 96); rel98 (fix98 and map98 together, 27 Nov: dive text 56, deck 95, changed on purpose); map98 (a company of the map's own layers whose own first business sentence states another principal business listed as other work); fix98 (changed on purpose, members no longer listed: dive text 55, deck 94); deck96 (changed on purpose, every live theme deck checked 26 Nov: dive text 54, deck 93); e90 (changed on purpose, the live R90 alcobev deck: dive text 53 so the kept dives carry the demerger and revenue-basis fixes); deck89 (changed on purpose, owner 25 Nov: the theme deck remade as research): deck 92; e89 (the owner's Alcoholic beverages deck, 25 Nov): RULES 80, PLACE_CARRY[80] = 79, EARLIER_MAX 35, dive text 52 (changed on purpose, e89); e85 (LIVE21A, the R84 decks): deck 91, dive text 51 (updated on purpose); e84 (LIVE20A, the R82 decks): RULES 79, PLACE_CARRY[79] = 78, EARLIER_MAX 34, deck 90, dive text 50, blog GEN 12 (updated on purpose); e83 (LIVE19A, the R81 decks): RULES 78, PLACE_CARRY[78] = 77, EARLIER_MAX 33, deck 89, dive text 49, blog GEN 11 (updated on purpose); e82 (LIVE18A, the R80 decks): RULES 77, PLACE_CARRY[77] = 76, EARLIER_MAX 32, deck 88, dive text 48 (updated on purpose); e81 (LIVE17A, the R79 decks): RULES 76, PLACE_CARRY[76] = 75, EARLIER_MAX 31, deck 87, dive text 47 (updated on purpose); e80 (LIVE16A, the R78 decks): RULES 75, PLACE_CARRY[75] = 74, EARLIER_MAX 30, deck 86, dive text 46 (updated on purpose); e79 (the live R77 decks): RULES 74, PLACE_CARRY[74] = 73, EARLIER_MAX 29, deck 85, dive text 45 (updated on purpose); e78 (the live R76 decks): RULES 73, PLACE_CARRY[73] = 72, EARLIER_MAX 28, deck 84, dive text 44 (updated on purpose); e77 (the live R76 decks): RULES 72, PLACE_CARRY[72] = 71, EARLIER_MAX 27, deck 83, dive text 43 (updated on purpose); fix20 (the live R75 decks): RULES 71 kept, deck 82, dive text 42 (updated on purpose); r69e (R69): RULES 71, PLACE_CARRY[71] = 70, EARLIER_MAX 26, deck 81, dive text 41 (updated on purpose); r68e (R68): RULES 70, PLACE_CARRY[70] = 69, EARLIER_MAX 25, deck 80, dive text 40 (updated on purpose); r67e (R67): RULES 69, PLACE_CARRY[69] = 68, EARLIER_MAX 24, deck 79, dive text 39 (updated on purpose); r66e (R66): RULES 68, PLACE_CARRY[68] = 67, EARLIER_MAX 23, deck 78, dive text 38 (updated on purpose); r65e (R65): RULES 67, PLACE_CARRY[67] = 66, EARLIER_MAX 22, deck 77, dive text 37 (updated on purpose); r64e (R64): RULES 66, PLACE_CARRY[66] = 65, EARLIER_MAX 21, deck 76, dive text 36 (updated on purpose); r63e (R63): RULES 65, PLACE_CARRY[65] = 64, EARLIER_MAX 20, deck 75, dive text 35 (updated on purpose); r62 (R62): RULES 64, PLACE_CARRY[64] = 63, EARLIER_MAX 19, deck 74, dive text 34 (updated on purpose); r60 (R60): RULES 63, PLACE_CARRY[63] = 62, EARLIER_MAX 18, deck 73, dive text 33 (updated on purpose); r59 (R59): RULES 62, PLACE_CARRY[62] = 61, EARLIER_MAX 17, deck 72, dive text 32 (updated on purpose); r582 (R58.2): RULES 61, PLACE_CARRY[61] = 60, EARLIER_MAX 16, deck 71, dive text 31 (updated on purpose); r581 (R58.1): RULES 60, PLACE_CARRY[60] = 59, EARLIER_MAX 15, deck 70, dive text 30 (updated on purpose); r58 (R58): RULES 59, PLACE_CARRY[59] = 58, EARLIER_MAX 14, deck 69, dive text 29 (updated on purpose); r572 (R57.2): RULES 58, PLACE_CARRY[58] = 57, EARLIER_MAX 13, deck 68, dive text 28 (updated on purpose); r571 (R57.1): RULES 57, PLACE_CARRY[57] = 56 (updated on purpose); p57 (R56 review): RULES 56, PLACE_CARRY[56] = 55, deck 67, dive text 27 (updated on purpose); t56 (R55 review): RULES 55, PLACE_CARRY[55] = 54, deck 66, dive text 26 (updated on purpose); v55 (R55 review): RULES 54, PLACE_CARRY[54] = 53, deck 65, dive text 25 (updated on purpose); c54 (R53 review): RULES 53, PLACE_CARRY[53] = 52, deck 64, dive text 24 (updated on purpose); d53 (R53): RULES 52, PLACE_CARRY[52] = 51, deck 63, dive text 23 (updated on purpose)  # (changed on purpose, deck119: dive text 62, deck 101, 3 Dec) # (changed on purpose, rel108 merging lane-acc123 and lane-deck119: dive text 63, deck 102) # (changed on purpose, deck171: deck 109, 11 Dec)


# ---------- P1: a financial company's other income; verified against arithmetic reproduced; † medians ----------
def bank_row(sym="HDFCBANK", name="HDFC Bank Limited"):
    from tests.test_r18_deck import bank_facts
    f = bank_facts(sym, name, [300000.0, 320000.0, 335000.0, 348615.0], [60000.0, 68000.0, 74000.0, 79219.0], 1500000.0, 14.0, 2.5, 1.3, 0.4, 3.1, 1.8)
    f["years"][-1].update({"other_income": 146848.0, "interest": 185491.0, "dep": 4195.0, "pbt": 102141.0, "tax_pct": 22.0})
    f["basis"] = "consolidated"
    return D.company_row("IN", sym, f)


def test_a_bank_s_other_income_is_never_called_income_outside_operations():
    """Fails before: twelve verified cases on the live Private banks deck said "income outside operations of ₹146,848 crore"."""
    r = bank_row()
    rec = r["verify"]["net"]
    assert rec["state"] == D.VERIFIED and "outside operations" not in rec["why"] and "outside operations" not in " ".join(rec["checks"])
    assert "non-interest income (other income: fees, commissions and treasury gains) of ₹146,848 crore is 185% of the net profit" in rec["why"]
    assert D.other_income_words({"profile": "other"}) == "income outside operations"
    assert D.other_income_words({"profile": "insurer", "bank": True}) == "other income"

