"""ov round 43, read on the 15 US companies whose sales moved most: a mortgage REIT read as a builder of margins, a newest quarter dropped in silence."""
from __future__ import annotations

from app.company_engine import family, serve
from app.theme_engine.contracts import to_json

Q = ["Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]


def page(industry: str, basis: str, sales: list, profit: list, **more) -> dict:
    years = [{"year": f"Dec {y}", "sales": s, "profit": p, "op": s * 2.1, "opm": None, "worth": 900.0, "roe": 9.0, "dep": 5.0, "cfo": 80.0}
             for y, s, p in ((2021, 700.0, 270.0), (2022, 890.0, 277.0), (2023, 893.0, 188.0), (2024, 952.0, 252.0), (2025, 1063.0, 328.0))]
    return {"v": 12, "region": "US", "symbol": "ZZB", "name": "Zed Bancshares Inc", "exchange": "NYSE", "industry": ["Finance", industry], "currency": "USD",
            "unit": "$ million", "years": years, "price": 30.0, "price_at": "2026-12-30", "market_cap": 3600.0, "revenue_basis": {"key": basis, "year": "Dec 2025"},
            "quarters": [{"quarter": q, "sales": s, "profit": p, "sales_yoy": None} for q, s, p in zip(Q, sales, profit)], **more}


def built(pf: dict) -> tuple[object, str]:
    i = {"schema": "company-inputs/1", "source": "admin", "region": "US", "symbol": "ZZB", "as_of": "2026-12-30", "page_facts": pf, "quarters": pf["quarters"]}
    b = serve.build("US", "ZZB", built_at="2026-12-31T00:00:00+00:00", inputs=i)
    return b.model, str(b.spec if isinstance(b.spec, dict) else to_json(b.spec))


def test_a_trust_paid_in_interest_is_a_mortgage_reit_and_has_no_ebitda_margin():
    """Blackstone Mortgage Trust: "The EBITDA margin was 211.8%", its interest added back to a revenue that is already net of it."""
    pf = page("Real Estate Investment Trusts", "bank_total", [250.0] * 8, [70.0] * 8)
    m, spec = built(pf)
    assert m.header.family == "mortgage_reits" and family.is_lender("mortgage_reits")
    assert "EBITDA margin was" not in spec and "Operating costs took" not in spec and " bills" not in spec
    land = built(page("Real Estate Investment Trusts", "line", [250.0] * 8, [70.0] * 8))[0]
    assert land.header.family == "reits"                       # one that owns its buildings stays one


def test_the_newest_quarter_is_said_when_its_revenue_is_not_shown():
    """United Community Banks' Sep 2026: a loss of $140 m, its revenue below nothing: the quarters' page ended at June with no word."""
    pf = page("State Commercial Banks", "bank_nii", [251.0, 248.0, 260.0, 277.0, 278.0, 277.0, 279.0, None], [76.0, 71.0, 79.0, 91.0, 86.0, 84.0, 116.0, -140.0],
              sales_below_nil=["Sep 2026"])
    _, spec = built(pf)
    assert "Net profit in the newer Sep 2026 quarter was " in spec and "Its revenue is not shown: the method page says why." in spec
    assert "statements, in $ million. Where a year or quarter" in spec and "., in $" not in spec
    whole = built(page("State Commercial Banks", "bank_nii", [250.0] * 8, [70.0] * 8))[1]
    assert "in the newer" not in whole
