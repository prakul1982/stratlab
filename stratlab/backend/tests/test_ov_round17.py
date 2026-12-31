"""ov r1, round 17 (31 Dec 2026): what the seventeenth reading found."""


def test_a_checks_note_ends_with_a_whole_clause():
    from app.intel.theme_data import CHECKS
    from app.theme_engine.contracts import FigureValue
    from app.theme_engine.figures import marks
    why = CHECKS["unit_gap"] + ": net profit −53 AUD million on revenue 0.3 AUD million; no stored line gives it"
    fv = FigureValue(key="net", value=-17000.0, unit="%", state="check", flags=["invalid", why], source={"kind": "page", "ref": "US:X"})
    assert marks.note_of(fv) == "invalid: net profit or loss 10 times its revenue or more"
    assert marks._words("distress: under an insolvency or resolution process, by its own words") == "distress: under an insolvency or resolution process, by its own words"


def test_a_line_that_adds_to_another_is_no_cards_line():
    from types import SimpleNamespace as N
    from app.theme_engine.docs.sections import chain
    long = ("Newmont is primarily a gold producer with significant operations and/or assets in the United States, Papua New Guinea, Australia, Ghana, Suriname, "
            "Argentina, Dominican Republic, Chile, Peru, Ecuador, Mexico, and Canada.")
    ctx = N(model=N(companies={}, header=N(region="US")), lines={"NEM": [long, "Newmont is also engaged in the production of copper, silver, lead, and zinc."]}, blurbs={}, entries={})
    assert " also " not in chain.does_line(ctx, "NEM")
