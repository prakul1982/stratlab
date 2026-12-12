"""deck171 (the owner's review of the live NBFC deck, 11 Dec: "the decks are not good enough"): every theme deck, not only that one, prints no
"…" anywhere (a company's name wraps, a layer's "What it does" line is whole sentences, a column chart's names are numbered with a key where
they can't show whole, the footer always fits), no two value labels of a column chart are drawn over each other, a figure that is missing
prints "–" (never 0.0%), the appendix says "No reported figures yet" once, the catch-all group is "Other companies", and the layout check
lists any ellipsis on a page however it got there. Synthetic data only (tests/deck171_fixture.py)."""
import functools
import io
import re

import pytest

from app import deck
from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.deck171_fixture import LAYERS, THEME, live_deck
from tests.test_export import texts

ADDRESS = "stratlab.studio/themes/in/non-bank-lenders"           # the live deck's footer address: long enough to push the date out
DATE = re.compile(r"\d{2} [A-Z][a-z]{2} \d{4}")


@functools.lru_cache(maxsize=None)
def built():
    old = deck.theme_address
    deck.theme_address = lambda region, sector: ADDRESS
    try:
        v, slides = live_deck()
        pdf, gate = deck.build_theme_gated(v, pdf=True)
        free, _ = deck.build_theme_gated(v, pdf=True, marked=True)          # a Free plan's deck: "Made with StratLab" first in each footer
        pptx = deck.build_theme(v)
    finally:
        deck.theme_address = old
    return v, slides, pdf, gate, free, pptx


def pdf_pages(data: bytes) -> list[str]:
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]


def page(slides, start):
    return next(s for s in slides if s.title.startswith(start))


# ---------- 1. no ellipsis anywhere ----------
def test_the_live_shaped_deck_prints_no_ellipsis_and_passes_every_gate():
    _, slides, pdf, gate, free, pptx = built()
    assert gate["passed"] == gate["of"], [x for x in gate["items"] if not x["ok"]]
    for data in (pdf, free):
        for k, text in enumerate(pdf_pages(data), 1):
            assert "…" not in text and "..." not in text, (k, [ln for ln in text.splitlines() if "…" in ln or "..." in ln])
    from pptx import Presentation
    for k, sl in enumerate(Presentation(io.BytesIO(pptx)).slides, 1):
        for sh in sl.shapes:
            if sh.has_text_frame:
                assert "…" not in sh.text_frame.text and "..." not in sh.text_frame.text, (k, sh.text_frame.text)
    for s in slides:
        assert not [f for f in deck.probe(s) if f["kind"] in ("cut", "source", "ellipsis", "overlap", "broken", "rows")], s.title


def test_a_long_company_name_wraps_to_more_lines_and_is_never_cut():
    # the live Microfinance page: a narrow table beside its chart, long registered names, a median cell with a second figure
    head = ["Company", "Revenue", "Net margin", "ROE", "NII / assets", "Gross NPA", "Net NPA", "Year"]
    rows = [[n, "₹3,143 cr", "10.6%", "12.3%", "14.1%", "–", "–", "Mar 2026"] for n in
            ("Satinwood Creditcare Network Ltd", "Spandrel Sphoorty Financial Ltd", "Brightwater Creditaccess Grameen Ltd")]
    rows.append(["Median (companies)", "", "8.9% (4 of 5); 7.2% with the 1 † company", "6.2%", "13.9%", "2.2% (4 of 5)", "0.5% (4 of 5)", ""])
    b = {"head": head, "rows": rows, "widths": [2.6, 1.25, 1.25, 1.0, 1.2, 1.1, 1.0, 1.1], "tight": True, "compact": True, "strong": [3]}
    for w in (8.2, 7.4, 6.6):
        lay = deck.table_layout(b, w, 99)
        for r0, r1 in zip(rows, lay["rows"]):
            for v0, v1 in zip(r0, r1):
                assert not deck._cell_text(v1).endswith("…"), (w, v0, v1)
        year = head.index("Year")
        assert len(deck.wrap("Mar 2026", deck.BODY_MIN, lay["widths"][year] - 0.2)) == 1, (w, lay["widths"])       # item 6: one line
        s = deck.Slide("Layer 6 · Narrow", "A narrow table")
        s.add("table", (deck.M, deck.TOP, w, 4.6), **b)
        assert not [f for f in deck.probe(s) if f["kind"] in ("cut", "ellipsis", "source")], w
    # the live deck's microfinance page: every name whole
    _, slides, *_ = built()
    t = next(b_ for b_ in page(slides, "Layer 6 · Microfinance").blocks if b_["kind"] == "table")
    lay = deck.table_layout(t, t["box"][2], t["box"][3])
    assert [deck._cell_text(r[0]) for r in lay["rows"][:5]] == [deck._cell_text(r[0]) for r in t["rows"][:5]]


def test_a_layers_what_it_does_line_is_whole_sentences_never_cut():
    _, slides, *_ = built()
    for i, (layer, _, _, desc) in enumerate(LAYERS):
        s = page(slides, f"Layer {i + 1} · {layer}")
        intro = [p for b in s.blocks if b["kind"] == "text" for p in b["paras"] if str(p).startswith("What it does")]
        assert intro, s.title
        line = intro[0]
        assert line.endswith(".") and "…" not in line, line
        first = re.split(r"(?<=[.!?])\s+", desc)[0]
        assert first in line, (line, first)                     # at least its first sentence, whole
        tb = next(b for b in s.blocks if b["kind"] == "text" and line in b["paras"])
        assert len(deck.wrap(line, 12, tb["box"][2])) * deck._lh(12) <= tb["box"][3] + 0.06        # the line has the height it needs
    assert deck.said_whole("One sentence that is short. Another one.", 12, 30, 1) == "One sentence that is short. Another one."
    long_ = "A first sentence " + "that runs on and on " * 12 + "to its end. A second."
    assert deck.said_whole(long_, 12, 3.0, 2) == long_.split(" A second.")[0]       # the first sentence whole however long; never "…"


def test_a_column_charts_names_are_whole_or_numbered_with_a_key():
    cats = [x[0] for x in LAYERS] + ["Other companies"]
    labels, fs, key = deck.column_key(cats, 5.85 - 0.75, 11)          # the live chart's width under its table, beside the questions card
    assert key and [ls for ls in labels] == [[str(i + 1)] for i in range(len(cats))]
    for i, c in enumerate(cats):
        assert f"{i + 1} = {c}" in key
    assert fs >= deck.BODY_MIN and "…" not in key
    labels, fs, key = deck.column_key(cats, deck.CW - 0.75, 11)       # the full width: every name whole under its column
    assert not key and all(" ".join(ls) in cats or not ls[-1].endswith("…") for ls in labels)
    assert not any(ls[-1].endswith("…") for ls in labels)


LIVE_COLS = [("ROE", [14.2, 13.9, 11.6, 11.2, 12.2, 6.2, 3.8, 7.2], deck.BLUE), ("Net margin", [27.4, 26.1, 13.7, 21.4, 16.6, 8.9, 16.4, 29.4], deck.ORANGE)]


def test_value_labels_of_a_column_chart_never_touch_and_the_check_sees_it():
    cats = [x[0] for x in LAYERS] + ["Other companies"]
    b = {"kind": "columns", "box": (deck.M, 4.0, 6.6, 2.5), "title": "Median ROE and Net margin by layer", "how": deck.HOW["side"].format(a="ROE", b="Net margin"),
         "fmt": "pct", "cats": cats, "series": LIVE_COLS}
    x, y, w, h = deck.Probe()._title_box(b)
    cp = deck.column_plot(b, w, h)
    assert deck.boxes_overlap(cp["every"])                      # every label printed, as the live deck did: "11.6%13.7%" touch
    assert not deck.boxes_overlap(cp["boxes"])                  # the ones printed: none touches another
    assert sum(map(sum, cp["show"])) >= 1 and len(cp["boxes"]) == sum(map(sum, cp["show"]))
    assert deck.chart_readable({**b, "box": (deck.M, 2.6, 6.6, 4.0)}, (deck.M, 2.6, 6.6, 4.0))
    assert not deck.chart_readable({**b, "box": (deck.M, 2.6, 6.6, 4.0)}, (deck.M, 2.6, 6.6, 2.2))      # its key leaves no plot to read
    vmin, vmax, step = cp["scale"]
    assert vmin == 0 and vmax > 29.4 and step > 0               # room above the tallest column for its label
    s = deck.Slide("Layers side by side (1 of 2)", "Medians by layer")
    s.blocks.append(b)
    assert not [f for f in deck.probe(s) if f["kind"] in ("cut", "overlap", "ellipsis")]
    pdf = deck._render([s], "footer", "t", pdf=True)
    pptx = deck._render([s], "footer", "t", pdf=False)
    assert pdf[:4] == b"%PDF" and pptx[:2] == b"PK"
    text = pdf_pages(pdf)[0]
    assert "…" not in text and "1 = Infrastructure and power-sector financiers" in text
    # a wide chart of few columns prints every value
    wide = {**b, "box": (deck.M, deck.TOP, deck.CW, 4.0), "cats": ["A", "B"], "series": [("ROE", [11.6, 6.2], deck.BLUE), ("Net", [13.7, 8.9], deck.ORANGE)]}
    x, y, w, h = deck.Probe()._title_box(wide)
    assert all(all(r) for r in deck.column_plot(wide, w, h)["show"])


def test_the_layout_check_lists_any_ellipsis_on_a_page_however_it_got_there():
    s = deck.Slide("A page", "A headline")
    s.add("text", (deck.M, deck.TOP, deck.CW, 0.5), paras=["What it does: these lenders give small loans to borrowers in rural…"], size=12)
    s.add("text", (deck.M, deck.TOP + 1, deck.CW, 0.5), paras=["A figure ... and another."], size=12)
    kinds = {f["kind"] for f in deck.probe(s)}
    assert {"source", "ellipsis"} <= kinds
    refit, failed = deck.fit_slide(s)
    whys = [d["why"] for d in failed]
    assert any("ellipsis" in w for w in whys) and len([w for w in whys if "ellipsis" in w]) >= 2, whys
    # lists of names said with their count left, never "…" (the size line's no-value and based-abroad names, a smaller layer's cell)
    no_val = deck.no_value_words({"no_value_n": 6, "no_value": [{"name": f"Co {i}"} for i in range(6)]})
    assert "(Co 0, Co 1, Co 2, Co 3 and 2 more)" in no_val and "…" not in no_val
    far = deck.abroad_words({"abroad_listed": {"n": 5, "total_cap": 9.0, "names": [{"name": "TSMC"}, {"name": "ASML"}]}}, str)
    assert "(TSMC, ASML and 3 more)" in far and "…" not in far
    adani = ("Adani Enterprises Ltd has business interests in various economic areas such as mining, integrated resources management, mining "
             "services, commercial mining, new energy ecosystem, data center, airports, roads, copper and petrochemicals.")
    assert deck.layer_cell(adani, "Airport operators", 110).endswith("; among its work: airports")
    # a footer too long for its line is cut, and the check reads it as it prints
    s2 = deck.Slide("Another page", "A headline")
    s2.footer = "x" * 400
    assert any(f["kind"] == "cut" for f in deck.probe(s2))
    s2.footer = deck.footer_forms(ADDRESS, THEME, "11 Dec 2026")
    assert not deck.probe(s2)


def test_the_footer_always_prints_whole_with_its_date():
    forms = deck.footer_forms(ADDRESS, THEME, "11 Dec 2026")
    assert forms == f"{ADDRESS} · {THEME} · Theme deep dive · 11 Dec 2026" and forms.forms[0] == forms
    for head in ("StratLab", deck.MADE_WITH):
        got = deck.footer_fit(head, forms)
        assert deck._width(got, 9.5) <= deck.FOOT_W and got.endswith("Theme deep dive · 11 Dec 2026") and ADDRESS in got
    assert deck.footer_fit("StratLab", "x" * 400).startswith("StratLab · x")          # a plain text is its one form
    assert deck.footer_fit("StratLab", ("stratlab.studio/themes/in/defence · Defence · Theme deep dive · 11 Dec 2026",)).endswith("11 Dec 2026")
    assert "Non-bank lenders · Theme deep dive" in deck.footer_fit("StratLab", forms)          # the theme's name without its bracket
    _, _, pdf, _, free, _ = built()
    for data in (pdf, free):
        for k, text in enumerate(pdf_pages(data)[1:], 2):
            foot = next(ln for ln in text.splitlines() if "Theme deep dive" in ln)
            assert DATE.search(foot.split("Theme deep dive")[1]), (k, foot)


# ---------- 3. a missing figure is "–" ----------
def test_a_company_with_no_figures_prints_dashes_never_zero():
    _, slides, *_ = built()
    t = next(b for b in page(slides, "Layer 4 · Gold loan").blocks if b["kind"] == "table")
    # (changed on purpose, fix175: a company with no figure in any column takes no row; it is named in the page's note line)
    assert not [r for r in t["rows"] if not isinstance(r, dict) and "Grand Canyon" in deck._cell_text(r[0])]
    assert "No figures stored yet: Grand Canyon Spirits Distillery Ltd." in " ".join(str(p) for b in page(slides, "Layer 4 · Gold loan").blocks
                                                                                   for p in b.get("paras") or [])
    assert not any(deck._cell_text(c).startswith("0.0%") for r in t["rows"] if not isinstance(r, dict) for c in r)
    rng = next(r for r in t["rows"] if not isinstance(r, dict) and deck._cell_text(r[0]) == "Range")
    assert not any(deck._cell_text(c).startswith("0.0%") for c in rng), rng            # nor in the layer's range
    # at the source: a stored 0 beside no revenue and a nil profit is no figure
    r = D.validate_row({"symbol": "X", "revenue": None, "profit": 0.0, "roe": 0.0, "nii_assets": 0.0, "net": None, "cap": 600.0}, {}, None)
    assert r["roe"] is None and r["nii_assets"] is None
    r = D.validate_row({"symbol": "Y", "revenue": 100.0, "profit": 0.0, "roe": 0.0, "net": 0.0, "cap": 600.0}, {}, None)
    assert r["roe"] == 0.0                                       # a company with figures keeps a true zero
    amt = lambda x: "–" if x is None else f"₹{x:,.0f} cr"      # noqa: E731
    assert deck.co_cell({"revenue": None, "profit": 0, "roe": 0.0}, "roe", amt) == "–"
    assert deck.co_cell({"revenue": None, "profit": 0, "nii_assets": 0.0}, "nii_assets", amt) == "–"
    assert deck.co_cell({"revenue": 50.0, "profit": 0, "roe": 0.0}, "roe", amt) == "0.0%"


# ---------- 4. the appendix's note once ----------
def test_no_reported_figures_yet_is_said_once():
    _, slides, *_ = built()
    pages_ = [s for s in slides if s.title.startswith("Every company's figures")]
    assert len(pages_) >= 2
    said = [s.title for s in slides for b in s.blocks for p in b.get("paras") or [] if "No reported figures yet" in str(p)]
    assert said == [pages_[0].title], said
    assert "Grand Canyon Spirits Distillery Ltd" in " ".join(str(p) for b in pages_[0].blocks for p in b.get("paras") or [])


# ---------- 5. "Other companies" ----------
def test_the_catch_all_group_is_other_companies_and_its_key_is_kept():
    v, slides, *_ = built()
    long_ = B.other_label(THEME)
    assert long_ == "Other non-bank lenders (NBFCs and housing finance companies) companies"          # the stable key, unchanged
    assert any(x.get("layer") == long_ for x in v["layers"])                                       # the view keeps it
    titles = [s.title for s in slides]
    assert "Layer 8 · Other companies" in titles
    every = texts(slides)
    assert long_ not in every and "Other non-bank lenders (NBFCs & housing finance companies)" not in every
    assert deck.other_shown(long_) == "Other companies"
    assert deck.other_shown("Other cement companies") == "Other cement companies"
    assert deck.other_shown("Other test theme companies") == "Other test theme companies"
    assert deck.other_shown("Other oil and gas companies") == "Other oil and gas companies"
    assert deck.other_shown("Other lenders, insurers and brokers of every kind companies") == "Other companies"
    assert deck.other_shown("Other private banks (india) companies") == "Other companies"
    assert deck.other_shown("Housing finance") == "Housing finance"


def test_the_deck_version_is_bumped_once():
    assert deck.THEME_DECK_VERSION == 114          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck171)


@pytest.mark.parametrize("theme", ["Microfinance and small-ticket lenders to rural households and self-help groups (India)"])
def test_another_long_theme_name_keeps_the_rules(theme):
    old = deck.theme_address
    deck.theme_address = lambda region, sector: "stratlab.studio/themes/in/microfinance-and-small-ticket-lenders"
    try:
        v, slides = live_deck(theme)
        pdf, gate = deck.build_theme_gated(v, pdf=True)
    finally:
        deck.theme_address = old
    assert gate["passed"] == gate["of"], [x for x in gate["items"] if not x["ok"]]
    for k, text in enumerate(pdf_pages(pdf), 1):
        assert "…" not in text and "..." not in text, k
    assert any(s.title.endswith("· Other companies") for s in slides)
