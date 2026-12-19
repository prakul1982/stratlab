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
import re

import pytest

from app.deckkit import primer as GP          # rm199: moved from app/guide_primer.py
from tests.fake_theme_structures import _theme
from tests.test_guide168 import FAKE_PRIMER, page
from tests.test_theme1 import facts
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)

A = lambda n, r="": {"name": n, "role": r}      # noqa: E731
FLOWS = {
    "pharma": ([A("Pharma companies", "Make and offer medicines."), A("Chemists and stockists", "Stock and hand out medicines."),
                A("Export buyers", "Purchase generic medicines abroad."), A("Innovator companies", "Hire makers for development."),
                A("Patients", "Pay for medicines."), A("Input suppliers", "Supply chemicals and ingredients."), A("Government", "Taxes and tenders.")],
               [("Chemists and stockists", "Pharma companies", "Medicine stock"), ("Export buyers", "Pharma companies", "Generic medicines"),
                ("Innovator companies", "Pharma companies", "Development and manufacturing"), ("Pharma companies", "Input suppliers", "Raw materials"),
                ("Pharma companies", "Government", "Taxes and fees"), ("Government", "Pharma companies", "Public tenders"),
                ("Patients", "Chemists and stockists", "Branded medicines")], "Patients"),
    "auto": ([A("Automotive companies", "Design, make and offer vehicles."), A("Dealers", "Offer vehicles to buyers."), A("Vehicle buyers", "Pay for vehicles."),
              A("Vehicle financiers", "Lend to buyers."), A("Component makers", "Make parts."), A("Raw material suppliers", "Provide steel and rubber.")],
             [("Dealers", "Automotive companies", "Vehicles bought for resale"), ("Automotive companies", "Component makers", "Parts and systems"),
              ("Automotive companies", "Raw material suppliers", "Steel, rubber, metals"), ("Vehicle buyers", "Dealers", "Vehicle purchase price"),
              ("Vehicle financiers", "Dealers", "Loan-funded vehicle payment"), ("Vehicle buyers", "Vehicle financiers", "Loan instalments and interest")],
             "Vehicle buyers"),
    "fmcg": ([A("FMCG companies", "Make and offer daily goods."), A("Distributors", "Carry goods to shops."), A("Retailers", "Offer goods to shoppers."),
              A("Consumers", "Purchase daily goods."), A("Raw material suppliers", "Supply oils and packaging."), A("Media and advertisers", "Carry ads.")],
             [("Distributors", "FMCG companies", "Goods for resale"), ("Retailers", "Distributors", "Goods for shelves"), ("Consumers", "Retailers", "Product purchases"),
              ("FMCG companies", "Raw material suppliers", "Raw materials and packs"), ("FMCG companies", "Media and advertisers", "Advertising"),
              ("Retailers", "FMCG companies", "Direct supplies to chains")], "Consumers"),
    "hospital": ([A("Hospital chains", "Run hospitals."), A("Patients", "Pay for care."), A("Health insurers", "Pay claims."), A("Government schemes", "Pay for care."),
                  A("Doctors", "Treat patients."), A("Medical suppliers", "Supply drugs and devices.")],
                 [("Patients", "Hospital chains", "Bills paid directly"), ("Health insurers", "Hospital chains", "Cashless claims"), ("Patients", "Health insurers", "Premiums"),
                  ("Government schemes", "Hospital chains", "Package rates"), ("Hospital chains", "Doctors", "Fees and salaries"),
                  ("Hospital chains", "Medical suppliers", "Drugs and devices")], "Patients"),
    "bank": ([A("Private banks", "Take deposits and lend."), A("Borrowers", "Take loans."), A("Depositors", "Keep money with banks."), A("RBI", "Regulates banks."),
              A("Employees and vendors", "Run the network.")],
             [("Borrowers", "Private banks", "Interest on loans"), ("Private banks", "Depositors", "Interest on deposits"), ("Borrowers", "Private banks", "Fees and card charges"),
              ("Private banks", "Employees and vendors", "Salaries and services"), ("Private banks", "RBI", "Cash reserve kept"), ("Depositors", "Private banks", "Deposits")],
             "Borrowers"),
}


def ratio_tile(slides, label):
    s = page(slides, "The numbers that matter here")
    return next(b["items"][0] for b in s.blocks if b["kind"] == "stats" and b["items"][0][0] == label)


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

