"""The Themes page's bars (the redesign, 30 Dec 2026): what each theme's middle company did over a year, from the stored moves, by the theme's own page address."""
from app import heatmap, public_themes as pub


def test_the_middle_company_of_each_theme_over_a_year(monkeypatch):
    links = {s: [("/themes/in/cement", "Cement", "Makers")] for s in ("A", "B", "C", "D")}
    links["A"] = links["A"] + [("/themes/in/two", "Two", "X")]
    links["B"] = [("/themes/in/cement", "Cement", "Makers"), ("/themes/in/two", "Two", "X")]
    at = 1 + heatmap.PERIODS.index("1y")
    row = lambda v: [100.0, *[None] * (at - 1), v, *[None] * (len(heatmap.PERIODS) + 2 - at)]          # noqa: E731
    asked = {"day": "2026-10-01", "stocks": {"A": row(10.0), "B": row(-4.0), "C": row(2.0), "D": row(None)}}
    monkeypatch.setattr(pub, "themes_of", lambda region: links)
    monkeypatch.setattr(heatmap, "load", lambda region: asked)
    monkeypatch.setattr(pub, "_YEARS", {})
    years, day = pub.middle_years("IN")
    assert day == "2026-10-01" and years == {"/themes/in/cement": (2.0, 3)}, "D has no price that far back; two companies have no middle worth a bar"
    asked["stocks"]["D"] = row(6.0)
    assert pub.middle_years("IN")[0] == years, "the same stored day is not worked out twice"
    asked["day"] = "2026-10-02"
    assert pub.middle_years("IN")[0] == {"/themes/in/cement": (4.0, 4)}
