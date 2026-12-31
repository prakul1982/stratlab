"""ov r36: one rule for a growth off next to nothing (a peer's is n.m., as the company's own; a theme says so beside it), and a caption that can't be read two ways."""
import pytest

from app.deepdive import tiny_base
from app.theme_engine.contracts import FigureValue
from app.theme_engine.figures import bounds as B


@pytest.mark.parametrize("years", (3, 5))
def test_a_growth_off_a_tiny_base_is_told_from_the_rate_as_from_the_figures(years):
    """B2Gold among AngloGold's peers: "+289.8%" a year over five years, where its own deck says n.m."""
    for times in (1.5, 8, 19, 21, 31, 33, 900):
        vals = [1.0, *[None] * (years - 1), float(times)]
        rate = (times ** (1 / years) - 1) * 100
        assert B.from_a_tiny_base(f"sales_{years}y", rate) == (tiny_base(vals, years) is not None), (years, times)


def test_a_theme_counts_it_and_its_row_says_so():
    """Left out, the fastest growers would pull a part's median down (US clinical-stage biotechs: +1.7% to -2.6%)."""
    from app.theme_engine.figures import marks
    figs = {k: FigureValue(key=k, value=v, unit="%", state="ok") for k, v in (("sales_5y", 289.8), ("sales_3y", 20.9))}
    got = B.apply(figs, "metals")
    assert got["sales_5y"].state == "ok" and marks.mark_of(got["sales_5y"]) == "unusual" and marks.note_of(got["sales_5y"]) == "grown from a tiny first year"
    assert not got["sales_3y"].mark


def test_a_peer_with_one_prints_no_rate():
    from app.company_engine.model import peers as P
    facts = {"industry": ["Gold and silver ores"], "currency": "USD", "growth": {"sales_cagr_5y": 289.8, "sales_cagr_3y": 20.9},
             "years": [{"year": "Dec 2024", "sales": 1902.0, "profit": 100.0}, {"year": "Dec 2025", "sales": 3061.0, "profit": 401.0}]}
    m = P._member("BTG", "B2Gold", "US", facts)
    assert m.figures["sales_cagr_5y"].state == "not_meaningful"


def test_the_caption_of_the_two_rows_says_where_they_stand():
    """"the company's own figure above its peers' median", over a debt of 0.3x and a median of 0.4x."""
    import inspect

    from app.company_engine.docs.sections import opening
    said = inspect.getsource(opening)
    assert "own figure above its peers" not in said and "on top, its peers' median under it" in said


def test_the_check_reads_the_title_of_the_parts_shown():
    """Round 35's own title ("Of the ten parts shown, ... leads on ROCE") was one the recomputing check did not know, so nothing would have caught it untrue."""
    from app import adds_up as A
    from tests.theme_engine import r2b_fixtures as TF
    from tests import test_adds_up as T
    slug = next(s for s in TF.golden_slugs() if "defence" in s)
    spec = T._theme(slug, "analysis")
    assert A.unproven("analysis", spec) == [] and not A.faults("analysis", spec)
    first = next(s for s in spec["sections"] if s["id"] == "scorecard")["headline_spans"][0]
    assert first["text"].startswith("Of the ") and first["text"].endswith(" parts shown, ")
    first["text"] = "Of the two parts shown, "
    assert any("parts are shown, not two" in x.what for x in A.faults("analysis", spec))
