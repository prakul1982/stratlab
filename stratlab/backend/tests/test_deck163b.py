"""deck163b (the owner, 10-11 Dec: "the deck still feels not a full industry view and a major lack of graphical representation ...
infographics ... graph explains everything better ... can we give more explanation points like what does the slide mean ... someone who
doesn't know anything about NBFC can get a brief"; "all updates you do, do them globally: every deck, not just NBFC"). Every body page of
every theme deck carries a picture, each picture a plain line on how to read it, and the deck opens with "How to read this deck": each
figure it shows in plain words (a lender's own terms only on a lender theme) and the marks its pages print. Facts only (SEBI): the gate's
prose rules read every new line. Synthetic data only."""
import functools
import re

import pytest

from app import deck
from tests.alcobev_fixture import alco_view
from tests.test_deck_look import full_view
from tests.test_r25_deck import EVERY

PICTURES = ("hbars", "columns", "lines", "split", "waffle", "scatter", "strip", "steps", "stats")
CHARTS = ("hbars", "columns", "lines", "split", "waffle", "scatter", "strip")
# pages of words by nature (the owner's own list: tailwinds and risks, dated updates), the glossary itself, and the questions the figures
# raise when no chart page had room for them
WORDS = ("Tailwinds and risks", deck.UPDATES_TITLE, deck.GLOSSARY_TITLE, "Questions the figures raise")
PICKED = {"alco": None, "fixture": None, "banks with filed figures": "bank", "US software with filed figures": "us", "NBFC and insurers (IN)": "nbfc",
          "60 companies (IN)": "sixty", "private banks (IN)": "pvt", "packaging (IN)": "pack"}
LENDERS = ("banks with filed figures", "NBFC and insurers (IN)", "private banks (IN)")


@functools.lru_cache(maxsize=None)
def built(name: str):
    if name == "alco":
        v = alco_view()
    elif name == "fixture":
        v = full_view()
    else:
        v = next(v for n, v, _ in EVERY if n == name)
    return deck.theme_plan(v)[0]


def story(slides):
    """The body's pages a reader turns through: not the cover, the contents, the appendix, a table's later pages or a layer's notes."""
    out = []
    for s in slides:
        if s.kind != "content" or deck.is_appendix(s) or s.title == "Contents":
            continue
        m = deck._PAGED.match(s.title)
        if (m and m.group(2) != "1") or s.title.endswith(("(continued)", "(notes)")):
            continue
        out.append(s)
    return out


def full_page(s) -> bool:
    """A page whose tables already fill its body to within the shortest picture's height (1.4 inches): the rows are never cut for a picture."""
    low = max((b["box"][1] + sum(deck.table_layout(b, b["box"][2], b["box"][3])["heights"]) for b in s.blocks if b["kind"] == "table"), default=deck.TOP)
    notes = min((b["box"][1] for b in s.blocks if b["kind"] in ("text", "cards") and b["box"][1] > low), default=deck.BOT)
    return notes - low < 1.4


@pytest.mark.parametrize("name", list(PICKED))
def test_every_body_page_carries_a_picture(name):
    slides = built(name)
    for s in story(slides):
        if s.title.startswith(WORDS):
            continue
        assert any(b["kind"] in PICTURES for b in s.blocks) or full_page(s), (name, s.title, [b["kind"] for b in s.blocks])


@pytest.mark.parametrize("name", list(PICKED))
def test_every_picture_says_in_plain_words_how_to_read_it(name):
    slides = built(name)
    for s in story(slides):
        for b in s.blocks:
            if b["kind"] not in CHARTS or s.title == deck.GLANCE_TITLE:          # the glance page has its own "How to read this page" note
                continue
            how = b.get("how") or ""
            assert len(how) >= 30 and how.endswith("."), (name, s.title, b.get("title"), how)
            assert deck.prose_flag(how) is None, (name, s.title, how)
            assert not re.search(r"\d", how), (name, s.title, how)          # the picture's figures are its own; the line explains, it states none
            assert how in deck.slide_texts(s)              # read by every check of the prose
    glance = next((s for s in slides if s.title == deck.GLANCE_TITLE), None)
    if glance:
        assert any("How to read this page" in p for b in glance.blocks for p in b.get("paras") or [])


@pytest.mark.parametrize("name", list(PICKED))
def test_every_gate_passes_and_nothing_is_cut(name):
    slides = built(name)
    gate = slides[0].gate
    assert gate["passed"] == gate["of"], (name, [x for x in gate["items"] if not x["ok"]], gate["dropped"][:6])
    for s in slides:
        got = [f for f in deck.probe(s) if f["kind"] in ("cut", "broken", "rows")]
        assert not got, (name, s.title, got[:3])
        for b in s.blocks if s.kind == "content" else ():           # (the cover's line under its tiles is its own size)
            if b["kind"] == "text":
                assert b.get("size", 14) >= deck.BODY_MIN or b.get("floor", deck.BODY_MIN) >= deck.BODY_MIN


@pytest.mark.parametrize("name", list(PICKED))
def test_how_to_read_this_deck_comes_right_after_the_contents(name):
    slides = built(name)
    titles = [s.title for s in slides]
    assert titles[1] == "Contents" and titles[2] == deck.GLOSSARY_TITLE, (name, titles[:4])
    g = slides[2]
    rows = [r for b in g.blocks if b["kind"] == "table" and b["head"][0] == "Term" for r in b["rows"]]
    terms = [r[0] for r in rows]
    assert terms[0] == "Median" and str(deck.MIN_BASE) in rows[0][-1]          # a median is of 3 companies or more
    shown = set(deck.shown_metrics([s for s in slides if s is not g]))
    for k in deck.GLOSSARY_ORDER:          # each term a figure the deck shows; the deck's common figures all explained
        label = deck.METRIC_NOTES[k][0]
        if k in shown and k not in deck.LENDER_TERMS:
            assert label in terms, (name, label, terms)
    for r in rows:
        assert all(str(c).strip() for c in r) and deck.prose_flag(" ".join(r)) is None, (name, r)
    marks = [r for b in g.blocks if b["kind"] == "table" and b["head"][0] == "Mark" for r in b["rows"]]
    said = {c for r in marks for c in r[::2] if c}
    assert "–" in said
    # the contents name the part it starts
    crow = next(b for b in slides[1].blocks if b["kind"] == "table")["rows"]
    assert crow[0][0] == deck.GLOSSARY_PART and crow[0][2] == "3"
    assert deck.body_fill(g) >= deck.FILL_MIN


@pytest.mark.parametrize("name", list(PICKED))
def test_a_lenders_own_terms_only_on_a_lender_theme(name):
    slides = built(name)
    g = next(s for s in slides if s.title == deck.GLOSSARY_TITLE)
    terms = " ".join(r[0] for b in g.blocks if b["kind"] == "table" and b["head"][0] == "Term" for r in b["rows"])
    lender_terms = ("NII / assets", "NPA")
    if name in LENDERS:
        assert any(t in terms for t in lender_terms), (name, terms)
    elif name in ("alco", "fixture", "US software with filed figures", "packaging (IN)"):
        assert not any(t in terms for t in lender_terms), (name, terms)


def test_a_lender_theme_draws_pb_against_roe_one_dot_a_company():
    slides = built("banks with filed figures")
    val = next(s for s in slides if s.title == "Valuation")
    dots = [b for b in val.blocks if b["kind"] == "scatter"]
    assert dots and len(dots[0]["items"]) >= 4 and dots[0]["xname"].startswith("ROE") and dots[0]["yname"].startswith("P/B")
    lead = {x["name"]: (x["roe"], x["pb"]) for x in next(v for n, v, _ in EVERY if n == "banks with filed figures")["sections"]["leaders"]}
    for label, x, y in dots[0]["items"]:          # each dot is the company's own two figures
        assert lead[label] == (x, y)


def test_a_valuation_page_with_a_full_width_table_draws_a_chart():
    slides = built("alco")
    val = next(s for s in slides if s.title == "Valuation")
    assert any(b["kind"] in CHARTS for b in val.blocks)


def test_the_value_chain_page_always_pictures_the_layers():
    for name in PICKED:
        for s in built(name):
            if s.title in ("The value chain by layer", "The value chain by layer (1 of 2)"):
                assert any(b["kind"] in ("hbars", "split") for b in s.blocks), (name, [b["kind"] for b in s.blocks])


def test_a_strip_shares_add_up_and_name_each_part_whole():
    """The split strips (each layer's or company's share of the revenue): every part positive, the shares of the bar add up to 100, and every
    legend name whole at 11 pt in its column (the gate cuts none)."""
    seen = 0
    for name in PICKED:
        for s in built(name):
            for b in s.blocks:
                if b["kind"] != "split":
                    continue
                seen += 1
                vals = [v for _, v, _ in b["items"]]
                assert all(v > 0 for v in vals) and round(sum(v / sum(vals) * 100 for v in vals)) == 100
                cols, _ = deck.split_cols(b["items"], b["box"][2])
                assert b["box"][3] + 0.01 >= deck.split_h(b["items"], b["box"][2], b.get("title"), b.get("how")) - 0.3 or b["box"][3] >= 1.0
    assert seen


def test_the_new_pictures_draw_in_both_files_from_the_shared_primitives():
    s = deck.Slide("Pictures", "Each kind drawn", eyebrow="Test")
    s.add("scatter", (deck.M, deck.TOP, 6.0, 4.5), title="P/B against ROE", how="Each dot is one company.", xname="ROE", yname="P/B",
          xfmt="pct1", yfmt="x1", items=[(f"Lender {i} Ltd", 10.0 + i * 1.5, 1.0 + i * 0.3) for i in range(8)])
    s.add("split", (deck.M + 6.4, deck.TOP, 5.7, 2.0), title="Shares", how="Each part is one company's share.",
          items=[("A", 50.0, "₹50 cr"), ("B", 30.0, "₹30 cr"), ("C", 20.0, "₹20 cr")])
    s.add("strip", (deck.M + 6.4, deck.TOP + 2.4, 5.7, 1.6), title="Gross NPA", how="Each dot is one company's figure.",
          items=[(f"Lender {i} Ltd", 1.0 + i * 0.2) for i in range(6)], fmt="pct1")
    assert not [f for f in deck.probe(s) if f["kind"] in ("cut", "broken")]
    pdf = deck._render([s], "footer", "t", pdf=True)
    pptx = deck._render([s], "footer", "t", pdf=False)
    assert pdf[:4] == b"%PDF" and pptx[:2] == b"PK"


def test_a_how_line_takes_its_room_so_the_chart_under_it_never_runs_over():
    b = {"kind": "hbars", "box": (0.6, 1.8, 4.0, 3.0), "title": "Market value by company", "how": deck.HOW["layer_cap"], "cats": ["A", "B"], "vals": [1, 2]}
    top = deck.chart_top(b)
    assert top >= 0.36 + deck.how_h(deck.HOW["layer_cap"], 4.0) - 0.01 and deck.how_h("", 4.0) == 0.0
    x, y, w, h = deck.Probe()._title_box(b)
    assert abs((y - 1.8) - top) < 0.08 and abs(h - (3.0 - top)) < 0.08
