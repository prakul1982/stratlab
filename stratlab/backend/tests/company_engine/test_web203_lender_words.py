"""web203 (the owner on HDFC Bank's page: the peers' heatmap said "Sales growth, five years"): a lender's or an insurer's top line is its
revenue, as the deck's lens words it everywhere else, in the scorecard beside the peers' median, the peers table and the peers headline;
anyone else keeps "Sales". The web page and the PDF deck are built from the same DocSpec sections, so both change."""
from app.company_engine import serve
from app.company_engine.docs.sections.base import top_line
from tests.company_engine import fake_company as F


def labels(model) -> list[str]:
    page = serve.web_page(model, "admin")
    out = []
    for s in page["docspec_web"]["sections"]:
        for b in s["blocks"]:
            cols = (b.get("meta") or {}).get("cols")
            out += [str(c.get("label")) for c in (cols if isinstance(cols, list) else []) if isinstance(c, dict)]
            out += [str(c.get("label")) for c in b.get("columns") or []]
            out += [str((b.get("meta") or {}).get(k) or "") for k in ("x_label", "y_label")] + [str(b.get("title") or ""), str(b.get("how_to_read") or "")]
    return out


def test_a_banks_growth_column_names_its_revenue_and_a_cement_makers_its_sales():
    bank = labels(F.bank())
    assert "Revenue growth, five years" in bank
    assert not any("Sales growth" in x or "the sales of" in x or x.startswith("Sales on") for x in bank)
    assert any(x.startswith("Where the revenue of the year") for x in bank)
    cement = labels(F.cement())
    assert "Sales growth, five years" in cement
    assert not any("Revenue growth" in x for x in cement)


def test_top_line_changes_only_a_lenders_or_an_insurers_words():
    class C:
        lender, insurer = True, False
    assert top_line(C, "Sales growth, five years") == "Revenue growth, five years"
    assert top_line(C, "sales growth over five years") == "revenue growth over five years"
    C.lender, C.insurer = False, True
    assert top_line(C, "Sales growth, five years") == "Revenue growth, five years"
    C.insurer = False
    assert top_line(C, "Sales growth, five years") == "Sales growth, five years"
