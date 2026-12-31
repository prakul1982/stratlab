"""The twenty-third reading round (a small lender, Airlines, a guide and a comparison)."""
from app.theme_engine.layout import paginate
from tests.theme_engine.test_ui197_fill import _pages, _short


def test_a_company_of_a_themes_deck_shares_its_page_with_nobody():
    """IndiGo's figures, with no name to them, stood under "Revenue at GMR Airports": a company's blocks are named by their page's title alone."""
    secs = lambda a, b: _pages(2) + [_short(a), _short(b)] + _pages(2)[::-1]          # noqa: E731
    body = lambda pg: [p.sections for p in pg.pages if p.kind != "appendix"]          # noqa: E731
    assert ["a", "b"] in body(paginate.paginate(secs("a", "b"), floor=3))          # two other short pages still share one
    for pair in (("profile:X", "profile:Y"), ("profile:X", "b"), ("a", "profile:Y")):
        got = body(paginate.paginate(secs(*pair), floor=3))
        assert [pair[0]] in got and [pair[1]] in got


def test_two_short_pages_of_one_company_still_share_one():
    pages = _pages(2) + [_short("profile:X"), _short("profile:X")] + _pages(2)[::-1]
    body = [p.sections for p in paginate.paginate(pages, floor=3).pages if p.kind != "appendix"]
    assert body.count(["profile:X"]) == 1
