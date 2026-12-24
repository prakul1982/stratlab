"""ux124: the live21 B review's backend findings."""
import re


def _v(evs):
    rows = [{"symbol": f"S{i}", "name": f"Co {i}", "page": None, "cap": "$1B", "cap_v": 1.0, "revenue": None, "year": None, "evidence": ev}
            for i, ev in enumerate(evs)]
    return {"region": "US", "label": "Semis", "slug": "semis", "name": "semis", "members": len(rows), "all": len(rows), "evidence": None,
            "older": False, "rechecking": False, "summary": "", "prices": None, "day": None, "indexable": True,
            "layers": [{"name": "Fabless", "companies": rows, "evidence": None}]}


def test_r005_no_membership_cell_is_empty():
    """Fails before: the Membership column's cell was "" for every description-verified company (live21 R-005)."""
    from app import public_themes as P
    html = P.render(_v(["description_verified", "industry_code_supported"]))
    cells = re.findall(r'<td class="l"[^>]*>(.*?)</td>', html)
    assert "" not in cells and "checked in its own words" in cells
    assert "data-membership-note" not in html


def test_r004_a_theme_page_is_built_once_per_keep(monkeypatch):
    """Fails before: every ask the edge didn't answer rebuilt the page (TTFB 1.5 to 2.2 s on /themes)."""
    from app import public_themes as P
    n = {"c": 0}
    def build():
        n["c"] += 1
        return "<p>x</p>"
    P._pages._d.clear()
    assert P._kept("t:1", build) == P._kept("t:1", build) and n["c"] == 1
