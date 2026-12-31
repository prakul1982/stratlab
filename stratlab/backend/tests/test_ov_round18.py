"""ov r1, round 18 (31 Dec 2026): what the eighteenth reading found."""
from types import SimpleNamespace as N


def test_a_growth_that_prints_as_nil_is_no_growth(monkeypatch):
    from app.company_engine.narrative import headlines as H
    at = {}
    monkeypatch.setattr(H.R, "usable", lambda m, i: True)
    monkeypatch.setattr(H.R, "value", lambda m, i: at["v"])
    monkeypatch.setattr(H, "cell", lambda m, i: {"text": f"{abs(at['v']):.1f}%", "ref": i})
    say = lambda v: at.update(v=v) or H.joined(H.spans(None, [H.Grew("Net profit", "co:X:profit_cagr_3y"), " a year over three years"]))      # noqa: E731
    assert say(0.04) == say(0.0) == "Net profit stayed level, 0.0% a year over three years"
    assert say(6.0) == "Net profit grew 6.0% a year over three years" and say(-8.0) == "Net profit fell 8.0% a year over three years"


def test_the_ring_counts_one_business_once_as_its_total_does(monkeypatch):
    from app.theme_engine.docs import derived
    layer = N(members=["A", "B", "TWIN", "NONE"])
    sales = {"A": 100.0, "B": 9.2, "TWIN": 9.2}
    monkeypatch.setattr(derived, "layer_of", lambda m, i: layer)
    monkeypatch.setattr(derived, "fig", lambda m, s, k: sales.get(s))
    m = N(aggregates={"layer:p:revenue:sum": N(extra={"netted": [{"symbol": "TWIN", "parent": "B", "how": "the same business's revenue, counted once"}]})})
    assert derived.resolve(m, "pic:others:p").value == 1                        # two companies have a revenue: the largest and one other
    assert derived.resolve(N(aggregates={}), "pic:others:p").value == 2


def test_a_dot_off_the_scale_stands_on_the_drawn_scales_edge():
    from app.theme_engine.viz.points import valuation_dots
    def scene(far):
        rows = [{"name": "Makers", "members": [{"name": f"C{i}", "value": v} for i, v in enumerate([20.0, 21.0, 22.0, 24.0, 26.0, 28.0, 30.0, far])]}]
        return valuation_dots(rows, w=6.0, h=3.0)
    sc = scene(700.0)
    off = [x for x in sc.items if getattr(x, "role", "") == "offscale"]
    grid = max(x.x1 for x in sc.items if getattr(x, "role", "") == "grid")
    assert len(off) == 1 and off[0].cx >= grid - 1e-6                           # not at 58x of a scale that runs to 60x
    assert any("off the scale" in str(vars(x)) for x in sc.items)


def test_a_groups_name_never_ends_a_page_alone():
    """Four tall rows that fill a page are no thin part, and a fifth row given to them never leaves a group's name behind."""
    from app.theme_engine.layout.paginate import _Paginator
    from app.theme_engine.layout.table import TableSpec
    from app.theme_engine.layout import tokens as tk
    names = ", ".join(f"Company {i} Therapeutics" for i in range(72))
    for few in range(1, 5):
        for lead in range(30, 62):
            rows = [[f"Mark {i}", "What it means"] for i in range(lead)] + [["Counted once", ""], ["One, revenue", "in another's"], ["Abroad", ""]] + [["Dollars", names]] * few
            bands = [False] * lead + [True, False, True] + [False] * few
            t = TableSpec(["Term", "What it means"], rows, [False, False], bands=bands)
            parts = _Paginator.even_parts(t, tk.CONTENT_W)
            assert parts[0][0] == 0 and parts[-1][1] == len(rows) and all(a[1] == b[0] for a, b in zip(parts, parts[1:]))
            assert not any(t.band(e - 1) for _a, e, _h in parts), (few, lead, parts)
            assert all(h <= tk.CONTENT_H + 1e-6 for *_x, h in parts)
