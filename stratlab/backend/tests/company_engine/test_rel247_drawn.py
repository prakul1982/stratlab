"""rel247 (the owner, 26 Dec, of IndiGo's deck: "the changes we made in illustration and everything, you're just doing it in themes, not in companies?"):
every main page of a company's deck leads with a drawing of its own figures, for a loss as for a profit, in every family and both markets. Here: which
drawing each page has, what each is made from when a figure is missing, how a loss is said, that no figure is lost, and the grades."""
from __future__ import annotations

import functools
import re

import pytest

from app.company_engine.docs import deck, drawn, per100, refs as R, year_cash
from app.company_engine.docs.sections.base import Ctx
from app.company_engine.gates import run as GR
from app.company_engine.narrative import headlines as H
from app.theme_engine import files
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.scene import Text
from app.theme_engine.viz import bold_account as A
from tests.company_engine import compare_fixtures as CF
from tests.company_engine import deck241_fixtures as FX
from tests.company_engine import fake_company as F
from tests.company_engine import fake_company2 as F2
from tests.company_engine import rel247_fixtures as I

MODELS = {"indigo": I.indigo, "indigo_thin": lambda: I.indigo("thin"), "indigo_young": lambda: I.indigo("young"), "tcs": FX.tcs, "msft": FX.us,
          "msft_plain": lambda: CF.model("msft"), "hdfcbank": lambda: CF.model("hdfcbank"), "gensol": lambda: CF.model("gensoleng"),
          "bank": F2.bank_full, "insurer": F2.insurer_full, "holding": F2.conglomerate, "thin": F.thin}


@functools.lru_cache(maxsize=None)
def made(key: str):
    m = MODELS[key]()
    d = deck.build(m)
    return m, d, files.pages_of(to_json(d))


def lead_of(d, sid: str):
    s = next((s for s in d.sections if s.id == sid), None)
    return next(b for b in s.blocks if not b.meta.get("web_only")) if s else None


def texts(p, tick: bool = True) -> str:
    return " ".join(" ".join(" ".join(t.lines).split()) for t, *_ in p.walk() if isinstance(t, Text) and (tick or t.role != "tick"))


# ---------- which picture ----------
DRAWN = {"business": {"coins", "coins_over"}, "lens": {"seats"}, "growth": {"ground"}, "margins": {"tracks"}, "cash": {"cash_flow"}, "working_capital": {"day_squares"},
         "balance": {"towers"}, "quarters": {"ground"}, "seasonality": {"year_dial"}, "ownership": {"hundred_shares"}, "events": {"dated_line"},
         "segments": {"parts_map"}, "peers": {"peer_circles", "scatter", "share_bars"},
         "lenders_quality": {"seats"}, "lenders_funding": {"seats"}, "lenders_capital": {"ground", "seats"}, "insurers_solvency": {"ground", "seats"},
         "insurers_persistency": {"seats"}}


@pytest.mark.parametrize("key", list(MODELS))
def test_every_main_page_leads_with_a_drawing(key):
    _m, d, _p = made(key)
    got = {s.id: lead_of(d, s.id).kind for s in d.sections if s.id in DRAWN}
    assert {k: v for k, v in got.items() if v not in DRAWN[k]} == {}
    assert len(got) >= 5


def test_the_airlines_deck_has_the_whole_set():
    kinds = lambda key: {b.kind for s in made(key)[1].sections for b in s.blocks if not b.meta.get("web_only")}            # noqa: E731
    assert {"coins_over", "seats", "ground", "tracks", "cash_flow", "towers", "year_dial", "hundred_shares", "dated_line"} <= kinds("indigo")
    # changed on purpose, rel247's follow-ups: an airline files its customers' days alone, a line of its cash page; a company with more keeps the squares
    assert "day_squares" not in kinds("indigo") and "day_squares" in kinds("holding")


@pytest.mark.parametrize("key", list(MODELS))
def test_no_page_is_cut_covered_or_small(key):
    _m, _d, pages = made(key)
    for i, p in enumerate(pages):
        assert [f.message for f in check_scene(p) if f.code in ("L1", "L5")] == [], i
        assert not p.overflow and not p.cut, i
        assert all(t.size >= 11 for t, *_ in p.walk() if isinstance(t, Text) and " ".join(t.lines).strip()), i


@pytest.mark.parametrize("key", ["indigo", "indigo_thin", "indigo_young", "gensol", "insurer", "holding", "bank", "msft_plain"])
def test_every_figure_the_old_charts_held_is_still_printed(key, monkeypatch):
    """By id, and as words: the pages as they were (the web page's sections laid out as a deck) against the drawn ones; an axis's ticks are no data."""
    from app.theme_engine.gates.consistency import printed
    m, d, pages = made(key)
    old = d.model_copy(update={"sections": S.web_sections(d.sections)})
    monkeypatch.setattr(files, "COVERS", {})
    before = " ".join(texts(p, tick=False) for p in files.pages_of(to_json(old)))
    monkeypatch.undo()
    figure = re.compile(r"[−+]?[₹$]?\d[\d,]*(?:\.\d+)?(?:%|x| lakh cr| cr| tn| bn| mn)?")
    gone = set(figure.findall(before)) - set(figure.findall(" ".join(texts(p) for p in pages)))
    assert {x for x in gone if not re.fullmatch(r"\d{1,2}", x)} == set()
    assert {p.ref for p in printed(to_json(old))} <= {p.ref for p in printed(to_json(d))}


def test_powerpoint_draws_the_same_pages():
    import io

    from pptx import Presentation
    _m, _d, pages = made("indigo")
    got = Presentation(io.BytesIO(files.draw(pages, "pptx", "t")))
    assert len(got.slides) == len(pages)
    said = " ".join(sh.text_frame.text for s in got.slides for sh in s.shapes if sh.has_text_frame)
    assert "102.82" in said and "beyond it" in said


# ---------- a loss is said as a loss ----------
@pytest.mark.parametrize("key", ["indigo", "indigo_thin", "indigo_young"])
def test_no_title_earns_less_than_nothing(key):
    _m, d, _p = made(key)
    heads = [s.headline for s in d.sections] + ["".join(str(x.get("text") or "") for x in b.meta["headline_spans"]) for s in d.sections for b in s.blocks
                                                if b.meta.get("headline_spans")]
    assert any("lost ₹2,394 cr" in h for h in heads)
    assert any("it spends ₹102.82" in h for h in heads)
    assert any("net loss of ₹2,394 cr" in h for h in heads)
    # a title with a negative amount names it as something earned, kept or made
    assert [h for h in heads if re.search(r"−₹", h) or re.search(r"\b(earned|keeps|kept|earns)\b", h)] == []


def test_a_profit_is_still_earned():
    _m, d, _p = made("hdfcbank")
    assert " earned ₹" in d.sections[0].headline and "lost" not in d.sections[0].headline


def test_only_an_amount_or_a_margin_below_nil_and_a_growth_have_a_size():
    m = made("indigo")[0]
    Y = Ctx(m).Y
    assert R.display(m, f"st:profit@{Y}#size") == "₹2,394 cr"
    for ref in ("co:INDIGO:roe#size", f"st:sales@{Y}#size", "st:profit@Mar 2025#size"):
        with pytest.raises(R.UnknownRef):
            R.resolve(m, ref)


# ---------- the coins ----------
def test_a_loss_years_coins_pass_the_hundred_by_the_loss():
    m = made("indigo")[0]
    Y = Ctx(m).Y
    assert per100.parts(m, Y) == []
    ps = per100.spent(m, Y)
    sales, lost = R.value(m, f"st:sales@{Y}"), R.value(m, f"st:profit@{Y}")
    assert sum(p["value"] for p in ps) == pytest.approx(100 - lost / sales * 100, abs=0.01)
    assert R.display(m, f"per100:spent@{Y}") == "₹102.82" and R.display(m, f"per100:short@{Y}") == "₹2.82"


def test_lines_that_do_not_add_up_leave_the_profit_and_everything_else(monkeypatch):
    m = made("indigo")[0]
    Y, real = Ctx(m).Y, per100._line
    monkeypatch.setattr(per100, "_line", lambda mm, k, y: None if k in ("expenses", "ebitda") else real(mm, k, y))
    assert [p["key"] for p in per100.spent(m, Y)] == ["costs"]
    g = made("gensol")[0]                      # its costs line is not stored
    assert [p["key"] for p in per100.parts(g, Ctx(g).Y)] == ["costs", "profit"]
    assert sum(p["value"] for p in per100.parts(g, Ctx(g).Y)) == pytest.approx(100)


# ---------- what each is made from when a figure is missing ----------
def without(m, *lines):
    st = m.statements.model_copy(deep=True)
    for k in lines:
        if k in st.lines:
            st.lines[k] = []
        elif hasattr(st, k):
            setattr(st, k, [])
    return m.model_copy(update={"statements": st})


def test_the_cash_is_drawn_from_what_is_stored():
    m = made("indigo")[0]
    Y = Ctx(m).Y
    whole = year_cash.parts(m, Y)
    assert {p["side"] for p in whole} == {"in", "out"}
    assert sum(R.value(m, p["ref"]) for p in whole if p["side"] == "in") == pytest.approx(sum(R.value(m, p["ref"]) for p in whole if p["side"] == "out"), rel=0.01)
    some = year_cash.parts(without(m, "cfi", "cff"), Y)          # capital spending alone
    assert some and {p["ref"] for p in some} != {p["ref"] for p in whole}


def test_the_skyline_is_the_cover_of_a_company_with_no_closes():
    cover, hills = made("indigo_thin")[2][0], made("indigo")[2][0]
    assert "a building a year" in texts(cover) and "₹84,962 cr" in texts(cover)
    assert "of its share price" in texts(hills)


def test_customers_days_that_are_the_whole_cycle_are_drawn_once():
    m = made("indigo")[0]
    b = drawn.days(Ctx(m))
    assert len(b.meta["rows"]) == 1 and "whole cash conversion cycle" in b.meta["rows"][0]["text"]


def test_with_no_peers_the_margins_run_to_the_companys_best_year():
    b = lead_of(made("gensol")[1], "margins")
    assert not any(r["peer"] for r in b.meta["rows"]) and any(r["best"] for r in b.meta["rows"])


def test_a_drawing_with_no_room_leaves_the_chart_that_was_there():
    old = S.visual("kpi_tiles", "old", "", {"tiles": []}, "x")
    assert drawn.lead(None, [old]) == [old]
    long = drawn.draw("dated_line", "x", [{"on": "2026-01-01", "date": "1 Jan 2026", "name": "word " * 900, "text": "", "key": ""}], "x", 3.0)
    assert drawn.settled(long) is None and drawn.lead(long, [old]) == [old]


def test_a_card_has_a_picture_for_its_kind_of_figure():
    def card(text, v, **kw):
        return {"name": "A measure", "cell": {"text": text, "value": v}, **kw}
    sc = A.seats([card("40.0%", 40, share=True), card("2.5x", 2.5, times=True), card("+20.0%", 20, change=True), card("131.0%", 131, of="Profit", set="Cash"),
                  card("7", 7)], w=12.1, h=5.0)
    said = texts(sc)
    assert "Year before" in said and "Now" in said and "Profit" in said and "Cash" in said and not sc.overflow and not sc.cut


def test_a_filings_own_title_and_a_holders_name_stay_anothers_words():
    """"Buy-back of shares" is the filing's title, never our advice (S1), on the drawn line as on the cards it took the place of."""
    m = made("indigo")[0]
    ev = m.events[0].model_copy(update={"label": "Buy-back of shares", "text": "Recommendation of a buy-back"})
    r = GR.docs(m, deck.build(m.model_copy(update={"events": [ev, *m.events[1:]]})))
    assert [f.message for f in r.findings if f.code == "S1"] == []
    us = made("msft")[0]
    if lead_of(made("msft")[1], "ownership"):
        assert all(x["name"]["outlet"] == "holder" for x in lead_of(made("msft")[1], "ownership").meta["rows"] if isinstance(x["name"], dict))
    assert us.header.region == "US"


def test_a_company_below_nil_loses_money_on_its_equity():
    m, d, _p = made("indigo")
    head = next(s for s in d.sections if s.id == "peers").headline
    assert "lost money on its equity" in head and "earns" not in head
    assert set(H.LOSES) <= set(H.STANDS)


def test_a_page_draws_the_figure_its_title_states():
    _m, d, _p = made("insurer")
    s = next(s for s in d.sections if s.id == "margins")
    drawn_ = {r["own"]["text"] for r in s.blocks[0].meta["rows"]}
    assert {x["text"] for x in s.headline_spans if str(x.get("ref") or "").startswith("rs:")} <= drawn_


# ---------- what the owner saw ----------
def test_the_bridges_two_line_label_stays_over_the_foot():
    _m, _d, pages = made("indigo")
    p = next(p for p in pages if "Other income and" in texts(p) and "Operating costs took" in texts(p))
    foot = min(y + t.y for t, _x, y, *_ in p.walk() if isinstance(t, Text) and "Source: company filings" in " ".join(t.lines))
    label = max(y + t.y + 0.2 for t, _x, y, *_ in p.walk() if isinstance(t, Text) and "one-offs" in " ".join(t.lines))
    assert label < foot


def test_days_of_three_and_five_have_a_whole_axis_from_nil():
    from app.theme_engine.bridge import any_block
    from app.theme_engine.layout import blocks as LB
    from app.company_engine.model import build as MB
    inp = I.inputs(True, 10)                    # with its suppliers' days filed too, so the days have a page
    t = inp["long_piece"]["tables"]["ratios_table"]
    t["rows"]["Days Payable"] = [float(3 + i % 3) for i in range(len(t["cols"]))]
    d = deck.build(MB.build(inp, "x", MB.Readers()))
    b = next(b for s in d.sections if s.id == "working_capital" for b in s.blocks if b.kind == "small_multiples")
    sc = LB.to_layout_block(any_block(to_json(b))).build(w=12.1, h=4.5)
    ticks = [" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text) and t.role == "tick"]
    assert "0" in ticks and not [t for t in ticks if re.fullmatch(r"\d+\.\d+", t)]


# ---------- the grades ----------
def test_a_loss_maker_with_all_its_data_grades_as_high_as_the_thin_one():
    """best.choose serves the fresh build when it has no P0: the full one had none of the old deck's excuses."""
    got = {k: GR.whole(I.built(*a), I.built(*a).spec) for k, a in {"full": (True, 10), "thin": (False, 10), "young": (True, 3)}.items()}
    for r in got.values():
        assert [(f.code, f.message) for f in r.findings if f.severity == "P0"] == []
    assert got["full"].score >= got["thin"].score and got["full"].grade <= got["thin"].grade


def test_the_web_pages_chart_keeps_its_words_beside_the_decks_drawing():
    """A sentence is said once a section, so the drawing (whose line no slide prints) leaves "whose profit it is" to the web page's chart."""
    from app.company_engine.docs import deck
    from tests.company_engine import fake_company2 as F2
    spec = deck.build(F2.bank_full())
    words = {b.id: b.how_to_read for s in spec.sections for b in s.blocks}
    assert "Net profit is consolidated" in words["quarters"] and "Net profit is" not in words["drawn_quarters"]
