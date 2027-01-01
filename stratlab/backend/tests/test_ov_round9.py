"""The engine's review, round 9 (30 Dec 2026): what a reader found in more decks and themes, each as one rule of the shared engine."""
from types import SimpleNamespace as NS

import pytest

from app.theme_engine.narrative import blurbs as B


# ---------- a company's own words ----------
@pytest.mark.parametrize("text,out", [
    ('It is among the oldest companies, with " Mafatlal" being one of its brands.', 'It is among the oldest companies, with "Mafatlal" being one of its brands.'),
    ("It offers travel - related services.", "It offers travel-related services."),
])
def test_a_descriptions_spaces_and_quotes(text, out):
    assert B.tidy(B.unheaded(text)) == out


def test_a_web_address_keeps_its_stop():
    assert ".com and .net" in B.tidy(B.unheaded("Verisign runs the registries of .com and .net domains ."))


@pytest.mark.parametrize("line,name", [
    ("Baidu continued to consolidate the financial results of SLG into its own in accordance with U.S. GAAP as a majority shareholder.", "Baidu, Inc."),
    ("ZB, N.A. and AmegyBank are affiliates of Zions Bancorporation.", "Zions Bancorporation"),
])
def test_accounting_and_kinship_are_no_business(line, name):
    assert B.weak(line, name)


# ---------- names ----------
def test_letters_beside_a_number_in_a_name():
    from app import stock_pages as S
    assert [S.as_written(x) for x in ("L3harris Technologies", "1ST Source", "8X8", "Nextnav Inc", "3M Co", "B2Gold")] == \
        ["L3Harris Technologies", "1st Source", "8x8", "NextNav Inc", "3M Co", "B2Gold"]


def test_a_banks_legal_form_is_left_off():
    from app.theme_engine.narrative import text as T
    assert T.short_name("Zions Bancorporation, National Association") == "Zions Bancorporation"


# ---------- a part's name ----------
@pytest.mark.parametrize("name,out", [
    ("eVTOL and drone makers selling own aircraft", "eVTOL and drone makers"),
    ("Towers, data centres and niche property owners", "Towers, data centres and niche property"),
    ("Specialty alloys, aggregates and nuclear fuel suppliers", "Specialty alloys, aggregates and nuclear fuel"),
    ("Store retailers of home, auto and beauty goods", "Store retailers of home and auto"),
    ("Hotels and resorts and education and courses", "Hotels and resorts and education"),
    ("Integrated paper and board mills", "Integrated paper and board mills"),
])
def test_a_long_part_name_ends_where_a_phrase_ends(name, out):
    from app.theme_engine.universe import layers as L
    assert L.shorter_name(name) == out and len(L.shorter_name(name).split()) <= L.NAME_WORDS


@pytest.mark.parametrize("name", ["Quantum processor makers and unrelated product firms", "Quantum processor makers and shell companies of the exchange"])
def test_a_long_part_name_keeps_the_words_that_say_who_else_is_in_it(name):
    """ov266: cut to "Quantum processor makers", the part named fewer companies than it held, with the sales of them all."""
    from app.theme_engine.universe import layers as L
    assert L.shorter_name(name) == name


def test_a_name_that_opens_on_a_small_letter_of_its_own():
    from app.theme_engine.universe import layers as L
    assert L.clean_name("eVTOL makers", "Aerospace") == "eVTOL makers" and L.clean_name("room makers", "Aerospace") == "Room makers"


# ---------- theme decks ----------
def _ctx(slug: str):
    from app.theme_engine.docs.sections.base import Ctx
    from tests.theme_engine import r2b_fixtures as F
    model, _about = F.golden(slug)
    return Ctx(model=model, kind="analysis")


def test_a_column_with_a_figure_for_no_part_is_left_out(monkeypatch):
    from app.theme_engine.docs.sections import figures as FG
    from tests.theme_engine import r2b_fixtures as F
    ctx = _ctx(F.golden_slugs()[0])
    cell = lambda m, ref: {"text": {"ebitda": "12.0%", "roe": "–", "roce": "few"}[ref.split(":")[2]]}          # noqa: E731
    monkeypatch.setattr(FG.S, "safe_cell", cell)
    keys = lambda lid: [(k, f"layer:{lid}:{k}:median") for k in ("ebitda", "roe", "roce")]          # noqa: E731
    rows, ks = FG._layer_table(ctx, keys)
    assert ks == ["ebitda"] and rows and all(set(r["cells"]) == {"part", "ebitda"} for r in rows)
    monkeypatch.setattr(FG, "usable", lambda c, ref: ref == "theme:roce:median")
    assert FG._layer_table(ctx, keys, whole=True, layers=ctx.model.layers)[1] == ["ebitda", "roce"]          # the row of all the companies has it


def test_parts_that_print_the_same_figure_lead_together(monkeypatch):
    from app.theme_engine.docs.sections import depth as D
    from tests.theme_engine import r2b_fixtures as F
    ctx = _ctx(F.golden_slugs()[0])
    text = lambda sec: "".join(s["text"] for s in sec.headline_spans)          # noqa: E731
    assert " leads the parts on " in text(D.scorecard(ctx))
    real = D.S.ref_cell
    monkeypatch.setattr(D.S, "ref_cell", lambda m, ref: {**real(m, ref), "text": "3.9%"} if ref.startswith("layer:") else real(m, ref))
    parts = D._largest_parts(ctx, 10)[:2]
    monkeypatch.setattr(D, "_largest_parts", lambda c, n: parts)
    assert " and " in text(D.scorecard(ctx)) and "Of the two parts shown, " in text(D.scorecard(ctx)) and " lead on " in text(D.scorecard(ctx)) and "each with a median of 3.9%" in text(D.scorecard(ctx))


def test_the_mix_speaks_plain_words():
    from app.theme_engine.docs.sections import lens as L
    assert L._area_name(None, {"id": "unmapped", "name": "Not mapped to a segment"}, "reported") == "Other segments"
    assert L._area_name(None, {"id": "board", "name": "Boards"}, "reported") == "Boards"


def test_the_parts_a_chart_leaves_out_end_on_a_full_stop(monkeypatch):
    from app.theme_engine.docs.sections import figures as FG
    monkeypatch.setattr(FG, "layer_name", lambda c, lid: lid)
    assert FG.dropped_note(None, [{"member": "A", "why": "no median P/E"}, {"member": "B", "why": "too few companies for a median P/E"}]) == \
        "A: no median P/E. B: too few companies for a median P/E."
    assert FG.dropped_note(None, []) == ""


# ---------- company decks ----------
def _peer(sym, revenue, net, cap=100.0):
    from app.company_engine.contracts import PeerMember
    from app.theme_engine.contracts import FigureValue
    f = lambda k, v: FigureValue(key=k, value=v, state="ok")          # noqa: E731
    figs = {"revenue": f("revenue", revenue), "net_margin": f("net", net), "ebitda_margin": f("ebitda", net + 5.0), "cap": f("cap", cap)}
    return PeerMember(symbol=sym, name=sym, figures=figs)


def test_one_set_of_accounts_is_one_peer():
    from app.company_engine.model import peers as P
    a, b, c, me = _peer("RNTZ", 12.3456, -22.5123), _peer("SKK", 12.3456, -22.5123), _peer("OTHER", 50.1, 4.2), _peer("ME", 77.7, 3.3)
    same = P._one_set_of_accounts(me, [a, b, c])
    assert len(same) == 1 and set(same) | set(same.values()) == {"RNTZ", "SKK"}
    twin = _peer("TWIN", 77.7, 3.3)
    assert P._one_set_of_accounts(me, [twin, c]) == {"TWIN": "ME"}          # the company itself is the one kept


@pytest.mark.parametrize("pbt,tax,net,says", [(384.0, 28.0, 358.0, "more"), (100.0, 25.0, 75.0, ""), (100.0, 25.0, 40.0, "less"), (5.0, 25.0, 4.6, "")])
def test_a_net_profit_the_tax_rate_does_not_lead_to_says_so(monkeypatch, pbt, tax, net, says):
    from app.company_engine.docs.sections import opening as O
    v = {"st:pbt@Mar 2026": pbt, "rs:effective_tax@Mar 2026": tax, "st:profit@Mar 2026": net}
    monkeypatch.setattr(O, "usable", lambda c, r: r in v)
    monkeypatch.setattr(O, "raw", lambda c, r: v[r])
    monkeypatch.setattr(O, "cell", lambda c, r: {"text": str(v[r]), "ref": r})
    text = "".join(s["text"] for s in O._after_tax(NS(Y="Mar 2026")))
    assert (f" is {says} than profit before tax of " in text) if says else text == ""


def test_the_tax_rate_is_said_once():
    import inspect

    from app.company_engine.docs.sections import closing as C
    src = inspect.getsource(C)
    assert src.count('"rs:effective_tax"') == 1 and '("Tax rate", "rs:effective_tax")' in src and "st:tax_pct" not in src


def test_a_cut_line_keeps_a_number_with_its_unit():
    from app.deckkit.text import whole_clause
    t = "Acquisition-related dilution from the MHP deal is expected to reduce margin by about 50 basis points in the second half"
    assert whole_clause(t, 90) == "Acquisition-related dilution from the MHP deal is expected to reduce margin"
    assert whole_clause("Press release - TCS selected by Agfa to support the AI-led transformation of its global IT operations", 64) == "Press release - TCS selected by Agfa"
    assert whole_clause("Sales were expected to reach the mark of 5,000 in 2026, which is the plan of the whole company", 60).endswith("2026")


def test_letters_a_pdf_draws_as_one():
    from app.company_engine.words import rejoined
    assert rejoined("we'll make all e\u01aforts to climb") == "we'll make all efforts to climb" and rejoined("a \ufb01rm no\u019fce") == "a firm notice"


def test_a_filing_with_no_subject_is_its_kind():
    from app.company_engine.docs.sections import market as K
    assert K.card_name("Other update: Updates") == "Other update" and K.card_name("Order: Larsen") == "Order: Larsen"


def test_years_that_end_within_half_a_year_share_a_column():
    from datetime import date

    from app.company_engine.compare import doc as D
    p = lambda *x: [(date(y, m, 28), s, f"{lab} {y}") for y, m, lab, s in x]          # noqa: E731
    cols = D.columns(p((2026, 6, "Jun", "KLAC"), (2025, 6, "Jun", "KLAC"), (2026, 10, "Oct", "AMAT"), (2025, 10, "Oct", "AMAT")), 6, years=True)
    assert [c["label"] for c in cols] == ["Jun 2025 / Oct 2025", "Jun 2026 / Oct 2026"]
    # from the latest back: a December year stands beside the June year after it, not the one before
    cols = D.columns(p((2026, 6, "Jun", "MSFT"), (2025, 6, "Jun", "MSFT"), (2025, 12, "Dec", "GOOGL"), (2024, 12, "Dec", "GOOGL")), 6, years=True)
    assert [c["label"] for c in cols] == ["Dec 2024 / Jun 2025", "Dec 2025 / Jun 2026"]


def test_a_page_with_no_line_leads_with_bars_and_a_line_keeps_its_page():
    from app.company_engine.compare import doc as D
    line = object()
    assert D._or_bars([line, None], ("never drawn",)) == [line, None]          # a page with a line is as it was


def test_a_name_a_letter_off_takes_todays():
    from app.theme_engine.narrative.blurbs import under_which_name
    assert under_which_name("Incorporated in 1980, Dhanlaxmi Fabric Ltd deals in textiles.", "Dhanlaxmi Fabrics Ltd", True) == "Incorporated in 1980, Dhanlaxmi Fabrics deals in textiles."
    said = "Bajaj Finance is mainly engaged in lending."
    assert under_which_name(said, "Bajaj Finance Limited", True) == said


def test_one_set_of_accounts_has_one_return_on_equity():
    from tests.company_engine.test_cfix193_peers import _peer_reader
    from app.company_engine.model import peers as P
    from tests.company_engine import cdeck1a_fixtures as FX
    inp = FX.golden("gensoleng")
    got, _gaps = P.peer_set(inp, "capital_goods", False, _peer_reader(inp))          # peers of one revenue and margin whose returns differ are different companies
    assert got.enough and len(got.members) >= 8
