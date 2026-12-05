"""conv133 (LIVE23C-003/004): the investor index has a "Well-known investors" strip picked by a rule from the filings (the people named above 1% in
the most companies, with this quarter's moves), and a person's page says the date and the 1% floor next to the name."""
from app import investors, shareholders


def _stub(monkeypatch, n=10):
    people = {f"person {chr(97 + i)}": {"companies": {f"C{j}" for j in range(30 - i)}, "spelt": {f"Person {chr(65 + i)}": 30 - i}, "filed": "2026-11-01"}
              for i in range(n)}
    monkeypatch.setattr(investors, "_individuals", lambda: people)
    rows = [{"change": "new"}, {"change": "up"}, {"change": "up"}, {"change": "dropped"}, {"change": None}]
    monkeypatch.setattr(shareholders, "holdings", lambda keys: {"count": 0, "rows": rows})
    investors.forget()


def test_the_strip_is_the_most_named_people_with_their_moves(monkeypatch):
    _stub(monkeypatch)
    try:
        rows = investors.people()
        strip = investors._strip(rows)
        assert "data-well-known" in strip and "Well-known investors" in strip
        assert strip.count("<li>") == investors.WELL_KNOWN
        assert "Person A" in strip and "Person J" not in strip            # the first by companies named, not the tail
        assert "1 new, 2 raised, 1 no longer above 1%" in strip
        assert "not by hand" in strip
        assert "data-well-known" in investors.directory()
    finally:
        investors.forget()


def test_a_person_with_no_moves_says_so(monkeypatch):
    _stub(monkeypatch, n=2)
    monkeypatch.setattr(shareholders, "holdings", lambda keys: {"count": 0, "rows": []})
    investors.forget()
    try:
        strip = investors._strip(investors.people())
        assert strip.count("<li>") == 2 and "no change this quarter" in strip
    finally:
        investors.forget()


def test_the_person_page_says_the_date_and_the_floor():
    got = {"rows": [], "held": 0, "new": 0, "exited": 0, "filed": "2026-10-20", "changes": {}}
    page = investors.render({"name": "Person A", "slug": "person-a", "filed": "2026-10-20"}, got)
    assert "data-asof" in page and "smaller holdings are not shown" in page
    assert "as of 20 Oct 2026" in page
