"""deck96 (owner, 26 Nov: "ok go ahead"): every live theme deck checked for the classes of problem the Alcoholic beverages deck had
(Releases 90-92), each one found fixed as a rule for every theme."""
import copy
import functools

from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


def _texts(slides, title):
    out = []
    for s in slides:
        if s.title.startswith(title):
            for b in s.blocks:
                for r in b.get("rows") or []:
                    out += [deckkit_figures._cell_text(x) for x in ([] if isinstance(r, dict) else r)]
    return out


def _paras(s):
    return [str(p) for b in s.blocks if b["kind"] == "text" for p in b.get("paras") or []]


def test_a_recreational_boat_maker_is_not_confirmed_in_aerospace_and_defense_on_the_warship_builders_industry():
    # the live Aerospace and defense deck: MasterCraft, Malibu Boats, Twin Vee PowerCats, Vision Marine and NextBoat in its "Other" group,
    # members on the SEC's "Ship & Boat Building & Repairing", the warship builders' industry
    from app.intel import theme_data as D
    boat = {"ticker": "MCFT", "base": True, "basis": "industry", "industry": "Ship & Boat Building & Repairing",
            "what": "MasterCraft designs, manufactures and markets recreational performance sport boats"}
    navy = {**boat, "ticker": "HII", "what": "America's largest military shipbuilding company, building aircraft carriers and submarines for the U.S. Navy"}
    assert D.not_of_kind("US", "Aerospace and defense", boat, "")
    assert not D.not_of_kind("US", "Aerospace and defense", navy, "")
    assert not D.not_of_kind("US", "Aerospace and defense", {**boat, "what": ""}, "")          # no words read: never removed
    assert not D.not_of_kind("US", "Aerospace and defense", {**boat, "basis": "list"}, "")     # the theme's own list
    assert not D.not_of_kind("US", "Shipbuilding", boat, "") and not D.not_of_kind("IN", "Defence", boat, "")
    # its state: its own words describe other work, listed, in no figure
    assert D.evidence_state(boat, set(), "", status="unverified") == "not_confirmed"

