"""guide183: the review of the 11 Dec industry guides (rand3), each fix as a rule, with fake views and no network.

1. "How the money flows": every flow the primer gives is an arrow (Patients paying Chemists, Vehicle buyers paying Dealers and their
   financiers, Consumers paying Retailers), each payer left of whom it pays, nothing drawn over anything else; a flow no layout can draw is
   said under the picture, the fewest that way.
2. "The numbers that matter": the main business is the one with the most revenue (not the most companies), and its ratios are the theme's
   own medians, the analysis deck's figures, when it holds most of the theme's revenue.
3. One count of parts on every page: beyond eight, the smallest are one "Other parts".
4. The tailwinds and risks are the analysis deck's: every one when each list is four or fewer, else as many risks as tailwinds.
5. Plural theme names agree: "Private banks have", "Hospitals have".
6. The margins chart's labels never print over its years.
7. A page with no chart says so, its tiles at the top.
8. A rule that has ended is not named: the primer is asked for rules in force on its day, a rule it says has ended is left out."""
import copy
import datetime as dt


from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.test_guide168 import FAKE_PRIMER
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

A = lambda n, r="": {"name": n, "role": r}      # noqa: E731


# ---------- 5. plural theme names ----------
def test_plural_theme_names_agree():
    for name, plural in (("Private banks", True), ("Hospitals", True), ("Textiles", True), ("NBFCs", True), ("Utilities (Indian power, gas)", True),
                         ("Airlines and travel", False), ("Telecom", False), ("FMCG", False), ("Electronics", False), ("Logistics", False)):
        assert deckkit_text.plural_name(name) is plural, name


# ---------- 8. no rule that has ended ----------
def test_the_primer_asks_for_rules_in_force_and_leaves_out_one_that_has_ended():
    day = dt.date(2026, 12, 11)
    prompt = GP.system_prompt("IN", day)
    assert "TODAY: 11 December 2026" in prompt and "in force on" in prompt and '"in_force"' in prompt
    raw = copy.deepcopy(FAKE_PRIMER)
    raw["rules"] += [{"name": "FAME scheme", "line": "Supports the purchase and making of electric vehicles.", "in_force": "ended"},
                     {"name": "FAME II", "line": "Subsidies for electric vehicles under the scheme (2019-2024).", "in_force": "yes"},
                     {"name": "Old aviation policy", "line": "It was replaced by the national civil aviation policy."}]
    p = GP.validate(raw, ["Airlines"], GP.figure_ids("IN"), today=day)
    titles = [r["title"] for r in p["rules"]]
    assert "DGCA" in titles and not {"FAME scheme", "FAME II", "Old aviation policy"} & set(titles)
    assert p["as_of"] == "2026-12-11"
    assert GP.rule_ended("Scheme ran till March 2024.", day) and not GP.rule_ended("Electricity Act, 2003: sets the frame.", day)
    assert not GP.rule_ended("Tariffs for 2025-26.", day)
