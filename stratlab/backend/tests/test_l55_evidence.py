"""l55 (Release 55, the owner's review of the live R54 decks): every displayed count of the theme's members says its evidence states by name
(description-verified, industry-supported, not checked; own words describe other work where there are any), never one undifferentiated
"confirmed" total (FMCG "160 checked" was 97 confirmed by their own description + 63 kept on their official industry, MedDev 110 + 50); a
layer's companies and the informative layers' count say their evidence mix (Biotech: 242 in informative layers while 160 had the membership
check); the membership check's count is said apart from the count with figures. Synthetic themes only; no company or theme name in app code."""
import copy
import re
from datetime import date

from app import public_themes
from app.intel import theme_workbook as W
from tests.test_export import texts
from tests.test_r17_fixes import theme_a


CONFIRMED_COUNT = re.compile(r"(?<![Nn]ot )\bconfirmed \(?(?:of )?\d|(?<![\d,.])\d[\d,]* confirmed\b|\bconfirmed,? with (?:figures|the figure)", re.I)


# the live R54 FMCG deck's own words (pdftotext of scratchpad/lanes11/r54-decks/fmcg.pdf, pages 3-5), the two columns interleaved
FMCG_R54 = ("FMCG · FINDINGS\nKey findings\nHow far the figures go\n   Considered 211 · confirmed 160 (of 160     13 dated updates at 13 companies,\n"
            "   checked) · with figures 93 core members    picked by fixed rules\n"
            "StratLab · FMCG · Theme deep dive · 14 Nov 2026                Not investment advice · 3 / 50\n\f"
            "FMCG · FINDINGS\nData confidence\n"
            "                             211 in the exchange's industry list; 160 checked (the map's own picks, then the largest by\n"
            "                             market value, and 60 more reached by the membership check): 97 confirmed by their own            Only confirmed companies count in a median or\n"
            " Universe\n                             description, 63 kept on their official industry only, 0 whose own words describe other work;     total.\n"
            "                             51 not checked yet.\n"
            "Counts: Considered 211 · confirmed 160 (of 160 checked) · with figures 93 core members; confirmed, with figures (every median and total is of these) 93.\n"
            "StratLab · FMCG · Theme deep dive · 14 Nov 2026                Not investment advice · 4 / 50\n\f"
            "FMCG · APPENDIX\nEvery company's figures (1 of 8)\n95 confirmed companies with figures, one row each; Hindustan Unilever Limited is the largest\n"
            "StratLab · FMCG · Theme deep dive · 14 Nov 2026                Not investment advice · 32 / 50\n\f")


def test_the_public_page_and_the_workbook_say_each_state_by_name_and_each_layer_its_mix(monkeypatch):
    dive = {"evidence": {"A": "description_verified", "B": "industry_code_supported"}, "membership_check": {"outside": {"C": "industry_code_supported"}},
            "membership_evidence": {"description_verified": 1, "industry_code_supported": 1}}
    payload = {"value_chain": [{"layer": "Ships", "companies": [{"ticker": "A", "name": "A Ltd", "verified": True, "what": "builds ships"},
                                                                {"ticker": "B", "name": "B Ltd", "base": True, "basis": "industry", "verified": False}]},
                               {"layer": "Ports", "companies": [{"ticker": "C", "name": "C Ltd", "base": True, "basis": "industry", "verified": False},
                                                                {"ticker": "D", "name": "D Ltd", "base": True, "basis": "industry", "verified": False}]}]}
    monkeypatch.setattr(public_themes, "_dive", lambda r, n, p: dive)
    monkeypatch.setattr(public_themes, "_index_caps", lambda r: {})
    monkeypatch.setattr(public_themes.stock_pages, "companies", lambda r: set())
    v = public_themes.view({"region": "IN", "name": "Ships", "label": "Ships", "slug": "ships", "at": None}, payload)
    page = public_themes.render(v)
    assert "Membership: 1 description-verified, 2 industry-supported, 1 not checked." in page
    assert page.count("data-layer-evidence") == 2 and "1 description-verified, 1 industry-supported, 0 not checked</p>" in page \
        and "0 description-verified, 1 industry-supported, 1 not checked</p>" in page
    assert "confirmed by its own description" not in page and "description-verified (its own description was checked" in public_themes.METHOD
    # the workbook: each company's state, and each layer's companies by state
    wdive = {"evidence": {"A": "description_verified", "B": "industry_code_supported"}, "unit": "₹ crore", "sections": {},
             "layers": [{"layer": "Ships", "companies": [{"symbol": "A", "name": "A Ltd"}, {"symbol": "B", "name": "B Ltd"}]}]}
    name, rows, _, _ = W.companies(wdive, "IN")
    assert rows[0][-1] == "Membership evidence" and [r[-1] for r in rows[1:]] == ["Description-verified", "Industry-supported (official industry only)"]
    name, rows, _, _ = W.layer_medians(wdive, "IN")
    head = rows[0]
    at = head.index("Companies listed: Description-verified")
    assert head[at:at + 5] == ["Companies listed: Description-verified", "Companies listed: Industry-supported", "Companies listed: List-supported",
                               "Companies listed: Own words describe other work", "Companies listed: Not checked"]
    assert rows[1][at:at + 5] == [1, 1, 0, 0, 0] and rows[-1][at:at + 5] == [1, 1, 0, 0, 0]
    method = dict(W.method(wdive, "IN", "Ships", date(2026, 11, 14), {})[1][1:])
    assert "confirmed" not in method["How a layer's median is built"] and "description-verified" in method["Membership evidence"]
