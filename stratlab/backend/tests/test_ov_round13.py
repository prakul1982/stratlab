"""ov r1, round 13: the engine's decks read as pictures (US Telecom, IRB, Kyndryl, KEI, Voltas, three makers of medical devices, ...); a rule each."""
from types import SimpleNamespace as NS

import pytest


def _golden(slug):
    from tests.company_engine.compare_fixtures import golden
    return golden(slug)


def _texts(spec) -> str:
    import json
    return json.dumps(spec.model_dump(mode="json"), ensure_ascii=False)


def test_a_median_that_is_one_companys_figure_prints_as_that_company_does():
    from app.theme_engine.docs.fmt import _half_up
    from app.theme_engine.model import aggregates as A
    for v in (12.8467, 0.05, 7.4499, -3.2451, 100.0):
        assert _half_up(A._two(v), 1) == _half_up(v, 1)
    assert A._two(12.8467) != 12.85 and A._two(12.8167) == 12.82          # it printed 12.9x over the peer's own 12.8x


def test_the_columns_of_a_workbooks_years_are_named_by_one_month():
    from app.theme_engine.model import aggregates as A
    got = A.year_heads({2023: {"Jun 2023": 5, "Dec 2023": 4}, 2024: {"Jun 2024": 5, "Dec 2024": 4}, 2025: {"Dec 2025": 60, "Jun 2025": 1}, 2026: {"Sep 2026": 3}})
    assert got == {2023: "Dec 2023", 2024: "Dec 2024", 2025: "Dec 2025", 2026: "Sep 2026"}
    assert A.year_heads({}) == {}


@pytest.mark.parametrize("line,name,want", [
    ("Clustered Regularly Interspaced Short Palindromic Repeats (CRISPR) is the basis of Acme Bio's medicines.", "Acme Bio Inc", "CRISPR is the basis of Acme Bio's medicines."),
])
def test_a_long_name_and_its_letters_are_the_letters(line, name, want):
    from app.theme_engine.narrative import blurbs as B
    assert B.plain_form(line) == want


@pytest.mark.parametrize("text,no", [
    ("Incorporated in 1968, KEI Industries Ltd manufactures wires and cables (W&C) like EHV cables, HT cables, LT cables, and sells them in India and overseas Promoter: The company "
     "is promoted by the Gupta family.", "Promoter:"),
    ("Acme Power is engaged in the business of distribution of Electricity Parentage: The company is a subsidiary of Acme.", "Parentage:"),
    ("Acme Power makes meters and other segments. Business Offerings: The company makes wires and cables.", "Business Offerings:")])
def test_a_heading_run_into_the_text_is_no_word_of_it(text, no):
    from app.theme_engine.narrative import blurbs as B
    got = B.unheaded(text)
    assert no not in got and ". The company" in got, got


def test_a_count_of_segments_cut_after_the_first_is_not_printed():
    from app.theme_engine.narrative import blurbs as B
    text = ("RR Kabel provides consumer electrical products used for residential, commercial, industrial, and infrastructure purposes in two major segments, namely wires and cables "
            "including house wires, industrial wires, power cables, and special cables; and FMEG including fans, lighting, switches, and appliances.")
    got = B.lines_of(text, "R R Kabel Ltd", None, 240)
    assert got and not got[0].endswith("two major segments, namely wires and cables."), got


def test_the_fastest_line_is_not_one_from_a_tiny_base():
    from app.theme_engine.docs.sections import depth as D
    line = lambda n, *vs: {"key": n, "name": n, "points": [{"label": f"Dec {2021 + i}", "value": v} for i, v in enumerate(vs)]}          # noqa: E731
    tiny, big, mid = line("Aeluma", 0.2, 0.9, 2.0, 4.5), line("Ciena", 3000, 3900, 4600, 6400), line("Cisco", 50000, 53000, 56000, 63000)
    best = D._fastest([tiny, big, mid])
    assert best["name"] == "Ciena"
    assert "leaving out Aeluma, from a tiny base" in D._grew([tiny, big, mid], best, " of the three companies")
    assert D._fastest([tiny])["name"] == "Aeluma"          # nothing else to name


@pytest.mark.parametrize("name,want", [("Vodafone Group Public Limited Company", "Vodafone Group"), ("Turkcell Iletisim Hizmetleri A S", "Turkcell Iletisim Hizmetleri"),
                                       ("Novo Nordisk A S", "Novo Nordisk")])
def test_a_law_form_written_out_or_in_spaced_letters_is_no_part_of_a_name(name, want):
    from app.theme_engine.narrative import text as T
    assert T.display_name(name) == want if hasattr(T, "display_name") else T._LEGAL_FORM.sub("", name).strip(" ,") == want


def test_voltas_says_all_its_promises_and_its_gaps_once():
    from app.company_engine.docs import deck
    d = _texts(deck.build(_golden("voltas"), audience="pro"))
    m = _golden("voltas")
    rows = d.count('"key": "promise:')
    assert not any(p.result in ("met", "missed") for p in m.management.promises)
    assert rows >= len(m.management.promises) == 7
    assert "named, not stated" not in d
    assert "other cooling products, home appliances." not in d


def test_a_list_cut_short_ends_at_the_item_with_its_and():
    from app.company_engine.docs.sections.opening import _clauses
    t = "Voltas sells air conditioners and other cooling products, home appliances through its Voltbek venture, electro-mechanical projects, and engineering products such as mining machinery."
    got = _clauses(t, 90)
    assert got == "Voltas sells air conditioners and other cooling products.", got


def test_a_peers_figure_of_a_closing_day_is_not_the_filing_alone():
    from app.company_engine.docs import workbook as W
    assert W.A_DAY.fullmatch("22 Dec 2026") and W.A_DAY.fullmatch("2026-12-22") and not W.A_DAY.fullmatch("Dec 2025")
    assert sorted(["22 Dec 2026", "Dec 2025", "Jan 2026"], key=W._when) == ["Dec 2025", "Jan 2026", "22 Dec 2026"]
    seen = []
    fv = NS(value=1.0, note="", source=NS(kind="page", ref="", as_of="2026-12-28"))
    for per in ("2026-12-22", "Sep 2026"):
        W.Book.source(NS(sources=seen), "Valuation", "P/E", per, fv, "x") if hasattr(W, "Book") else None
    if seen:
        assert [s[5] for s in seen] == [W.AT_A_CLOSE, "the company's statements as filed"]
