"""deck167 (the owner's NBFC deck after the R82 re-check, 11 Dec): "Non-bank lenders" took in the State Bank, Bank of Baroda and Canara Bank
on the "bank" its name negates, and BHEL on its "Power" segment against the layer "Infrastructure and power financing"."""
from app.intel import must_consider as mc
from app.intel import theme_base as tb

NBFC = "Non-bank lenders (NBFCs and housing finance companies)"


def test_a_word_the_name_negates_names_no_curated_entry():
    assert tb.negated_words(NBFC) == {"bank"}
    assert tb.negated_words("Lenders other than banks") >= {"bank"} and tb.negated_words("Healthcare ex pharma") == {"pharma"}
    lists = [c["IN"] for c in tb.concepts_of(NBFC) if "IN" in c]
    assert lists and all("Public Sector Bank" not in x and "Private Sector Bank" not in x for x in lists)
    assert any("Housing Finance Company" in x for x in lists)
    assert any("Private Sector Bank" in c.get("IN", []) for c in tb.concepts_of("Private banks"))       # a theme of banks keeps them


def test_the_segment_recall_reads_the_theme_s_own_name_never_a_layer_s():
    w = mc.recall_words(NBFC)
    assert not (tb.kind_stems("Power") & w) and tb.kind_stems("Housing Finance") & w
    assert not (tb.kind_stems("Banking") & w)                                     # the negated word recalls nothing
    pool = [("BHEL", "BHEL", [{"name": "Power", "share_pct": 70.0}, {"name": "Industry", "share_pct": 30.0}]),
            ("HF", "A housing lender", [{"name": "Housing Finance", "share_pct": 90.0}, {"name": "Insurance", "share_pct": 10.0}])]
    got = [x["symbol"] for x in mc.segment_recall(w, pool)]
    assert got == ["HF"]
