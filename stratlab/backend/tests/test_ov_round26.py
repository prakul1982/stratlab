"""The twenty-sixth reading round (US banks and energy, Indian small companies, US Railroads, the Capital markets guide, AT&T beside its rivals)."""
import inspect
import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "app" / "company_engine"


def test_a_us_company_files_with_the_sec_and_files_no_shareholding_pattern():
    """Bank of America's method page: "The statements, quarters, shareholding and filings as filed with the exchange"."""
    from app.company_engine.docs import refs as R
    assert R.filed_with("US") == "the SEC" and R.filed_with("IN") == "the exchange"
    # no page words it for itself: a sentence that names the exchange as where a paper was filed asks filed_with, or stands on a page India alone has
    own = {"market.py": "split by who holds the shares, as filed with the exchange", "closing.py": "), filed with the exchange in "}
    for f in sorted((ENGINE / "docs" / "sections").glob("*.py")) + [ENGINE / "docs" / "drawn.py"]:
        for line in f.read_text().splitlines():
            code = line.split("  # ")[0]
            if re.search(r"(?:filed|filing) with the exchange", code) and not code.lstrip().startswith("#"):
                assert own.get(f.name, "\0") in code, (f.name, code.strip()[:120])


def test_the_method_page_says_it_by_market():
    from app.company_engine.docs.sections import base as B
    from app.company_engine.docs.sections import closing as C
    from tests.company_engine.fake_company import cement
    for region, want in (("US", "The statements, quarters and filings as filed with the SEC, and the closing prices."),
                         ("IN", "The statements, quarters, shareholding and filings as filed with the exchange, and the closing prices.")):
        m = cement()
        ctx = B.Ctx(m.model_copy(update={"header": m.header.model_copy(update={"region": region})}))
        steps = next(b for b in C.method(ctx).blocks if b.id == "how_made")
        assert want in str(steps.meta), region


def test_the_foreign_filers_of_a_us_theme_are_counted_by_the_form_they_file(monkeypatch):
    """US Railroads: "22 companies counted, 2 based abroad", Canadian Pacific Kansas City (its annual report a Form 10-K) and Canadian National among them."""
    from types import SimpleNamespace as NS

    from app.theme_engine.docs.sections import overview as O
    for n, want in ((0, ""), (1, "1 foreign filer"), (2, "2 foreign filers")):
        cos = {f"C{i}": NS(decision=NS(reasons=["based abroad and listed in the US (Form 20-F)"] if i < n else [])) for i in range(4)}
        model = NS(layers=[NS(members=list(cos))], companies=cos)
        assert len(O.refs.abroad_counted(model)) == n
        monkeypatch.setattr(O.S, "ref_cell", lambda m, ref, n=n: {"text": str(n)})
        assert "".join(x["text"] for x in O.abroad_spans(NS(model=model))) == want


def test_the_median_of_a_card_is_of_its_family_not_of_its_whole_industry():
    """Vedanta's operating margin card said 9.1% "is the middle one of its industry", Torrent Power's 19.4%: both of the oil and gas family. Round 27: nor "of its
    peers", another number on the peers' page (BSE: 59.1% of the exchanges and brokers it is read with, 68.7% of all its peers)."""
    from app.theme_engine.viz import bold_account as B
    src = inspect.getsource(B)
    assert "is the middle one of its family" in src and "middle one of its industry" not in src
