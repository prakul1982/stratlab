"""R211 (the owner's Automotive deck of 24 Dec): the money page has both its sides, and what the program adds is not said as the AI's."""
from app.theme_engine.docs.sections import depth as DP
from app.theme_engine.viz import flow

ONE_SIDED = {"actors": [{"name": "Vehicle makers", "role": "design, build and sell vehicles"}, {"name": "Component suppliers", "role": "make engines and wiring"},
                        {"name": "Tyre manufacturers", "role": ""}, {"name": "IT services", "role": "write the software"}],
             "flows": [{"from": 0, "to": 1, "for": "Parts supply"}, {"from": 0, "to": 2, "for": "Tyre supply"}, {"from": 0, "to": 3, "for": "Software services"}]}


def _t(c):
    return c.get("text") if isinstance(c, dict) else c


def test_a_map_nobody_pays_into_gets_its_customers():
    items, flows, head = DP.money_cells(ONE_SIDED)
    assert [_t(i["title"]) for i in items][-1] == "Their customers" and not items[-1]["title"].get("ai") and items[1]["title"].get("ai")
    assert {(f["a"], f["b"]) for f in flows} == {(0, 1), (0, 2), (0, 3), (4, 0)}
    assert "".join(x["text"] for x in head) == "Who pays vehicle makers, and where that money goes next"
    assert len(ONE_SIDED["actors"]) == 4                                         # the stored primer is not changed
    its = [{"title": _t(i["title"]), "text": _t(i["text"])} for i in items]
    sc = flow.money_flow(its, [{**f, "text": _t(f["text"])} for f in flows], w=11.9, h=5.0)
    assert not sc.overflow


def test_a_map_that_pays_nobody_gets_its_suppliers_and_a_whole_one_is_as_it_was():
    paid = {"actors": ONE_SIDED["actors"][:3], "flows": [{"from": 1, "to": 0, "for": "Vehicles"}, {"from": 2, "to": 0, "for": "Rebates"}]}
    got = DP.both_sides(paid)
    assert got["actors"][-1] == DP.COSTS and got["flows"][-1]["from"] == 0
    whole = {"actors": ONE_SIDED["actors"][:3], "flows": [{"from": 1, "to": 0, "for": "Vehicles"}, {"from": 0, "to": 2, "for": "Tyres"}]}
    assert DP.both_sides(whole)["flows"] == whole["flows"]
    assert "".join(x["text"] for x in DP.money_cells({**whole, "actors": [{"name": "IT services", "role": ""}, *whole["actors"][1:]]})[2]).startswith("Who pays IT services")
