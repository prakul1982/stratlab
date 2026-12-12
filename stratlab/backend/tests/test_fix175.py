"""fix175 (the owner's live NBFC deck, 11 Dec): (1) a lender in a layer whose name names the asset or borrower it finances (vehicles, gold,
homes, microfinance, infrastructure or power) whose own words say none of it (a credit-card issuer among vehicle financiers) moves to the
map's broad consumer / diversified / SME lending layer, else to "Other", with its reason; (2) a layer page's company table gives no row to a
company with no figure in any of its columns, naming it once in the page's note line, the appendix keeping it. Synthetic data only."""
import copy
import inspect

from app import deck
from app.intel import theme_base as B
from app.intel import theme_routes as TR

THEME = "Non-bank lenders (test)"
CARD = "Northwind Cards & Payment Services Ltd is a non-deposit accepting NBFC. The Company is engaged in issuing credit cards to consumers in India"


def co(sym, name, what, model="lending"):
    return {"ticker": sym, "name": name, "what": what, "industry": "Non Banking Financial Company (NBFC)", "base": True, "basis": "industry",
            "model": model, "model_confidence": "medium"}


def lender_map(broad=True):
    vc = [{"layer": "Vehicle finance and small lending NBFCs", "companies": [
              co("CARDX", "Northwind Cards & Payment Services Ltd", CARD),
              co("VEHX", "Ridgeway Motor Finance Ltd", "Ridgeway lends to buyers of commercial vehicles, tractors and two-wheelers"),
              co("SMLX", "Pebble Finvest Ltd", "Pebble Finvest is engaged in financing and investment activities"),
              co("NOWX", "Quiet Leasing Ltd", ""),
              co("TRDX", "Card Traders Ltd", "issuing credit cards to consumers", model="selling")]},
          {"layer": "Housing finance", "companies": [
              co("HOMX", "Lakeside Home Finance Ltd", "It is a subsidiary of a cooperative bank"),
              co("HFCX", "Brook Capital Ltd", "Brook Capital gives home loans to salaried borrowers"),
              co("OTHX", "Fennel Finance Ltd", "Fennel Finance is in the business of finance and investments")]}]
    if broad:
        vc.append({"layer": "Diversified consumer and SME lending", "companies": [co("DIVX", "Bajra Finance Ltd", "mainly engaged in lending")]})
    vc.append({"layer": B.other_label(THEME), "official": True, "basis": "rest", "companies": []})
    return vc


def where(vc):
    return {c["ticker"]: v["layer"] for v in vc for c in v.get("companies") or []}


# ---------- 1. a lender's layer names what it finances ----------
def test_a_card_issuer_leaves_the_vehicle_layer_for_the_broad_lending_layer():
    vc, rows = B.lend_kind_moves(lender_map(), None)
    at = where(vc)
    assert at["CARDX"] == "Diversified consumer and SME lending"
    assert at["VEHX"] == "Vehicle finance and small lending NBFCs"           # a real vehicle financier stays
    assert at["SMLX"] == "Vehicle finance and small lending NBFCs"           # the layer's "small lending NBFCs" half holds a lender of no kind
    assert at["NOWX"] == "Vehicle finance and small lending NBFCs"           # no words of its own stored: nothing to read, it stays
    assert at["TRDX"] == "Vehicle finance and small lending NBFCs"           # not a lender: the rule is the lenders' only
    card = next(r for r in rows if r["ticker"] == "CARDX")
    assert card["why"] == "its own words name credit cards, not vehicle finance"
    assert card["from"] == "Vehicle finance and small lending NBFCs" and card["to"] == "Diversified consumer and SME lending"
    moved = next(c for v in vc for c in v["companies"] if c["ticker"] == "CARDX")
    assert moved["moved"] is True and moved["refit"]["why"] == card["why"] and "fit" not in moved


def test_a_layer_of_one_kind_holds_only_lenders_whose_words_or_name_say_it():
    vc, rows = B.lend_kind_moves(lender_map(), None)
    at = where(vc)
    assert at["HOMX"] == "Housing finance"                    # its name says home
    assert at["HFCX"] == "Housing finance"                    # its words say home loans
    assert at["OTHX"] == "Diversified consumer and SME lending"
    assert next(r for r in rows if r["ticker"] == "OTHX")["why"] == "its own words don't name home loans"


def test_with_no_broad_lending_layer_the_lender_goes_to_other():
    vc, rows = B.lend_kind_moves(lender_map(broad=False), None)
    at = where(vc)
    assert at["CARDX"] == B.other_label(THEME)
    card = next(r for r in rows if r["ticker"] == "CARDX")
    assert card["to"] == "" or card["to"] == B.other_label(THEME)
    moved = next(c for v in vc for c in v["companies"] if c["ticker"] == "CARDX")
    assert moved["refit"]["to"] == ""


def test_words_kept_by_the_placement_are_read_before_the_map_line():
    words = {"SMLX": "Pebble Finvest gives personal loans to salaried borrowers"}
    vc, rows = B.lend_kind_moves(lender_map(), words.get)
    assert where(vc)["SMLX"] == "Diversified consumer and SME lending"
    assert next(r for r in rows if r["ticker"] == "SMLX")["why"] == "its own words name personal loans, not vehicle finance"


def test_layers_of_other_kinds_and_untouched_maps():
    assert [k[0] for k in B.layer_lend_kinds("Gold loan lenders and small NBFCs")] == ["gold"]
    assert [k[0] for k in B.layer_lend_kinds("Infrastructure and power-sector financiers")] == ["infra"]
    assert [k[0] for k in B.layer_lend_kinds("Microfinance lenders")] == ["micro"]
    assert B.layer_lend_kinds("Diversified consumer and SME lending") == []
    assert B.layer_lend_kinds("Investment and holding finance companies") == []
    gold = {"name": "Kestrel Finance Ltd", "model": "lending", "what": "Kestrel gives short loans against gold jewellery"}
    assert B.lend_kind_bar("Gold loan lenders and small NBFCs", gold, None) == ""
    micro = {"name": "Sunvale Creditcare Network Ltd", "model": "lending", "what": "loans in the Non-MFI segment to MSMEs"}
    assert B.lend_kind_bar("Microfinance lenders", micro, None) == ""
    # a map with no layer named for a kind of loan is left as it is
    vc = [{"layer": "Diversified consumer and SME lending", "companies": [co("CARDX", "Northwind Cards", CARD)]}]
    before = copy.deepcopy(vc)
    out, rows = B.lend_kind_moves(vc, None)
    assert rows == [] and out == before


def test_the_rule_runs_in_every_placement_and_the_rules_version_is_bumped():
    src = inspect.getsource(B.place_rest)
    assert "lend_kind_moves(out_vc, words_of)" in src and src.index("hold_reversals(out_vc, recent)") < src.index("lend_kind_moves(out_vc")
    assert B.RULES == 87 and TR.PLACE_CARRY[87] == 86 and TR.PLACE_CARRY[86] == 85 and TR.PLACE_CARRY[85] == 84 and TR.PLACE_CARRY[84] == 83 and TR.PLACE_CARRY[83] == 82 and TR.EARLIER_MAX == 42     # (changed on purpose, p0ac, 12 Dec: rules 87); (changed on purpose, depth184, 11 Dec: rules 86, EARLIER_MAX 41); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: rules 85, EARLIER_MAX 40); (changed on purpose, fix175)


# ---------- 2. a company with no figure takes no row on its layer's page ----------
def test_a_company_with_no_figure_in_any_column_takes_no_row_and_is_named_once():
    from tests.test_deck171 import built, page
    v, slides, *_ = built()
    gl = page(slides, "Layer 4 · Gold loan")
    t = next(b for b in gl.blocks if b["kind"] == "table")
    assert not [r for r in t["rows"] if not isinstance(r, dict) and "Grand Canyon" in deck._cell_text(r[0])]
    paras = [str(p) for b in gl.blocks for p in b.get("paras") or []]
    note = "No figures stored yet: Grand Canyon Spirits Distillery Ltd."
    assert sum(p.count(note) for p in paras) == 1, paras
    # its other rows are still there, the shell is still in the appendix
    assert len([r for r in t["rows"] if not isinstance(r, dict) and deck._cell_text(r[0]) not in ("Range",)
                and not deck._cell_text(r[0]).startswith("Median")]) >= 5
    every = [s for s in slides if s.title.startswith("Every company's figures")]
    assert any("Grand Canyon Spirits Distillery Ltd" in " ".join(str(p) for b in s.blocks for p in b.get("paras") or [])
               or any("Grand Canyon" in deck._cell_text(c) for b in s.blocks if b["kind"] == "table" for r in b.get("rows") or []
                      if not isinstance(r, dict) for c in r[:1]) for s in every)


def test_blank_rows_reads_the_table_columns_only():
    amt = lambda x: "–" if x is None else f"₹{x:,.0f} cr"      # noqa: E731
    cols = [("official_industry", "Industry", 1.7), ("revenue", "Revenue", 1.2), ("roe", "ROE", 1.0), ("net", "Net margin", 1.0)]
    cos = [{"symbol": "A", "revenue": None, "roe": None, "net": None, "official_industry": "NBFC", "year": "Mar 2026", "cap": 1587.0},
           {"symbol": "B", "revenue": 120.0, "roe": None, "net": None},
           {"symbol": "C", "revenue": None, "roe": 9.1, "net": None},
           {"symbol": "D", "revenue": None, "profit": 0, "roe": 0.0, "net": None}]          # a stored 0 beside no revenue is no figure
    assert deck.blank_rows(cos, cols, amt) == {"A", "D"}
    assert deck.blank_rows(cos, [("official_industry", "Industry", 1.7)], amt) == set()
    assert deck.no_figures_line([{"name": "Grand Oak Canyons Distillery Ltd."}, {"name": "Grand Oak Canyons Distillery Ltd."},
                                 {"symbol": "ZED"}]) == "No figures stored yet: Grand Oak Canyons Distillery Ltd, ZED."
    assert deck.THEME_DECK_VERSION == 114          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175)
