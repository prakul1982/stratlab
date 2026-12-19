"""Release 42 live decks: a figure printed as a multiple uses the real minus, and one that rounds to zero has no sign (the live
Defence deck's balance-sheet tiles printed "Range -0.00x to 2.64x": a company's debt to equity a hair below zero, through a
formatter of its own with a hyphen)."""
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)


def test_a_multiple_uses_the_real_minus_and_a_zero_has_no_sign():
    assert deckkit_figures._times(-0.001, 2) == "0.00x"
    assert deckkit_figures._times(0.004, 2) == "0.00x"
    assert deckkit_figures._times(-18.44, 2) == "−18.44x"
    assert deckkit_figures._times(2.64, 2) == "2.64x"
    assert deckkit_figures._times(-0.36) == "−0.4x"
    assert deckkit_figures._times(None) == "–"

