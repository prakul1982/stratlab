"""place213 (R213): the live US Semiconductors deck of 23 Dec led its contract foundries with Applied Materials, 93% of the layer's revenue. Its words
("the critical wafer fabrication tools our customers need to manufacture semiconductors") say what its customers make with what it sells."""
import gzip
import json
import pathlib

from app.intel import theme_base as B
from tests import test_exact_replay as X

AMAT = ("Applied Materials, Inc. is the leader in the materials engineering solutions used to produce virtually every semiconductor in the world. We are experts in "
        "the design, development, production, and servicing of the critical wafer fabrication tools our customers need to manufacture semiconductors.")
EQUIP = {"layer": "Chip equipment and subsystem suppliers", "description": "These companies build the lithography, etch and test machines that fabs use."}
FOUNDRY = {"layer": "Contract wafer foundries", "description": "These companies run their own fabs and make chips to the designs and orders of other companies."}
FABLESS = {"layer": "Fabless chip design", "description": "They design chips and have foundries make them."}
TW = B.kind_stems("Semiconductors")


def test_what_customers_do_with_a_product_is_not_its_makers_business():
    t = B._kind_read(AMAT).lower()
    assert "wafer fabrication tools" in t and "manufacture semiconductors" not in t and "produce virtually" not in t
    assert "equipment manufacturers" not in B._kind_read("We design chips. Our customers primarily include OEMs and communication equipment manufacturers.")
    assert "EPC" not in B._kind_read("It is India's largest maker of porcelain insulators and is closely associated with Indian Railways, OEMs & EPC companies.")
    assert "we manufacture chips" in B._kind_read("We manufacture chips for others").lower()       # its own work is read as before


def test_a_layers_own_phrase_says_what_it_sells():
    named = [EQUIP, FOUNDRY, FABLESS]
    assert B.sells_layer(EQUIP, named, AMAT, None, TW) and not B.sells_layer(FOUNDRY, named, AMAT, None, TW)
    c = {"ticker": "X", "name": "X Corp", "industry": "Semiconductors & Related Devices"}
    assert B.kind_home(c, EQUIP, named, AMAT, TW) == (None, "")
    maker = "We are a dedicated contract wafer foundry making wafers to our customers' designs."
    assert B.sells_layer(FOUNDRY, named, maker, None, TW) and not B.sells_layer(EQUIP, named, maker, None, TW)
    # materials that go into photolithography are no lithography machines
    assert not B.sells_layer(EQUIP, named, "It provides coatings and pads for photolithography and polishing.", None, TW)


def _origins(d):
    """{symbol: the map's own layer it was in before the last re-check moved it}, by the map's own names."""
    kept = d["kept"]
    after = {x["name"]: k for k, x in ((kept.get("model_names") or {}).get("rename") or {}).items() if x.get("name")}
    first = {x["name"]: k for k, x in (kept.get("rename") or {}).items() if x.get("name")}
    base = lambda v: X._HALF.sub("", v["layer"])      # noqa: E731
    was = {base(v): v["was"] for v in d["value_chain"] if v.get("was")}
    mine = {base(v) for v in d["value_chain"] if X._is_map_layer(v)}

    def own(n):
        seen = after.get(n, n)
        return was[n] if was.get(n) and seen == n else first.get(seen, seen)
    out = {}
    for v in d["value_chain"]:
        for c in v["companies"]:
            frm = ((d.get("moved_before") or {}).get(c["ticker"]) or [None])[0]
            out[c["ticker"]] = own(frm if frm in mine else base(v))
    return out


def test_the_captured_semiconductors_placement_worked_out_again(monkeypatch):
    path = pathlib.Path(__file__).parent / "golden" / "us-semiconductors" / "inputs.json.gz"
    d = json.load(gzip.open(path))["placement"]
    for v in d["value_chain"]:
        for c in v["companies"]:
            c.setdefault("basis", "list")
    # what an earlier placement wrote on a company is no input of this one
    monkeypatch.setattr(X, "_SPLIT_MARKS", (*X._SPLIT_MARKS, "refit", "placed_by", "kept_member", "held", "held_published", "sold_by", "line_says", "listed",
                                            "by_words", "words_over", "unfit", "fig_unread", "no_figure", "out_why"))
    out, _ = B.place_rest(X.pre_map(d, _origins(d)), d["theme"], lambda s: d["evidence"].get(s), ask=None, kept=d["kept"],
                          facts_of=lambda s: d["facts"].get(s) or {}, figures_of=lambda s: (d.get("figures") or {}).get(s), carried=True,
                          previous=d["previous"], published=d["published"], moved_before=d["moved_before"], off_before=d["off_before"])
    at = {c["ticker"]: v["layer"] for v in out["value_chain"] for c in v["companies"]}
    for s in ("AMAT", "LRCX", "KLAC", "TER", "ASML", "ATEYY", "KLIC", "FORM"):
        assert at[s] == "Chip equipment and subsystem suppliers", (s, at[s])
    for s in ("TSM", "UMC", "GFS", "TSEM"):
        assert at[s] == "Contract wafer foundries", (s, at[s])
    for s in ("NVDA", "AMD", "QCOM", "MRVL", "NVTS", "AMBQ"):
        assert at[s] == "Fabless chip design", (s, at[s])
    assert at["INTC"] == "Makers of their own products" and at["IMOS"] == at["AMKR"] == "Outsourced packaging and test"
    assert at["TXN"] == at["ADI"] == "Analog and power integrated device makers"
