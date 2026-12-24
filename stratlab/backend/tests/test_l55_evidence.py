"""l55 (Release 55, the owner's review of the live R54 decks): every displayed count of the theme's members says its evidence states by name
(description-verified, industry-supported, not checked; own words describe other work where there are any), never one undifferentiated
"confirmed" total (FMCG "160 checked" was 97 confirmed by their own description + 63 kept on their official industry, MedDev 110 + 50); a
layer's companies and the informative layers' count say their evidence mix (Biotech: 242 in informative layers while 160 had the membership
check); the membership check's count is said apart from the count with figures. Synthetic themes only; no company or theme name in app code."""
from app import public_themes


def test_the_public_page_says_each_state_by_name_and_each_layer_its_mix(monkeypatch):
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
    assert "How its companies were checked: 1 checked in their own words, 2 on their official industry only, 1 not checked yet." in page  # rel225 (changed on purpose: plain words on the public pages)
    assert page.count("data-layer-evidence") == 2 and "1 checked in their own words, 1 on their official industry only, 0 not checked yet</p>" in page \
        and "0 checked in their own words, 1 on their official industry only, 1 not checked yet</p>" in page
    assert "confirmed by its own description" not in page and "checked in its own words (its own description or filings were read" in public_themes.METHOD
    # (changed on purpose, R211, the owner 24 Dec: the workbook is made from the deck's model; each company's state and the theme's mix of them
    # are checked on it in tests/theme_engine/test_wb211_workbook.py)
