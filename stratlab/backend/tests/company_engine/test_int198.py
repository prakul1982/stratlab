"""int198 (Release 198 integration): the industry page's period and its "not stored yet" line stay compact (AMZN's and WMT's ran onto a
second page), and a segment stated at zero never breaks the treemap (BSE's and HDFCAMC's decks were not laid out)."""
from app.company_engine.docs.sections import lens as L
from app.theme_engine.viz import mix


def test_a_balance_over_a_years_flow_is_said_once_on_one_line():
    assert L.period_words("Dec 2025, over the fiscal year to Dec 2025") == "Year to Dec 2025"
    assert L.period_words("Jan 2026, over the fiscal year to Jan 2026") == "Year to Jan 2026"
    assert L.period_words("Sep 2025, over the fiscal year to Dec 2025") == "Sep 2025; year to Dec 2025"
    # every other period as before
    assert L.period_words("Mar 2026") == "Mar 2026"
    assert L.period_words("6 months to Sep 2026, annualised") == "Six months to Sep 2026, annualised"


def test_a_segment_stated_at_zero_has_an_empty_tile_and_the_rest_are_laid_out():
    boxes = mix._squarify([60.0, 40.0, 0.0], mix.Box(0, 0, 100, 50))
    assert len(boxes) == 3 and boxes[2].w == 0 and boxes[2].h == 0
    assert abs(sum(b.w * b.h for b in boxes) - 5000) < 1e-6
    sc = mix.segment_mix([{"name": "BSE", "parts": [{"name": "Transaction charges", "value": 70.0},
                                                    {"name": "Services", "value": 30.0}, {"name": "Other", "value": 0.0}]}],
                         w=6, h=3, form="treemap")
    assert "Other" in " ".join(sc.meta.get("small") or [])


def test_the_measures_with_no_value_are_one_compact_line_of_names():
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    from tests.company_engine.test_lens200 import BUILT_AT, capture
    inp = capture("dmart")                                   # retail: eleven measures not stored yet
    b = serve.build(inp["region"], inp["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    sec = next(s for s in b.spec.sections if s.kind == "lens")
    spans = next(bl for bl in sec.blocks if bl.id == "lens_missing").rows[0]["spans"]
    names = [x for x in spans if x.get("name")]
    assert len(names) == 6                                  # (changed on purpose, depth210: at most six of them named, then "and others")
    assert all("(" not in x["text"] for x in names)        # names only: units are in the table of every measure
    words = "".join(x["text"] for x in spans)
    assert " and others." in words
    # (changed on purpose, depth210: the owner's words for a reader, never "stored")
    assert words.startswith("Not found in the documents read so far: ") and len(words) < 330, words
