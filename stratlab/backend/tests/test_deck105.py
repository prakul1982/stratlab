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
