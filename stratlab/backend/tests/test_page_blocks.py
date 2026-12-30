"""The outlined boxes of the public pages the server draws (app/page_blocks.py, the owner 29 and 30 Dec 2026): one rule for every page."""
import re
from pathlib import Path

from app import page_blocks as pb, stock_pages as sp

ICONS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "kit" / "blocks" / "icons.tsx"


def test_the_drawings_are_the_apps_own():
    app = ICONS.read_text(encoding="utf-8")
    flat = lambda d: re.sub(r"(\.\d*?)0+(?=\D|$)", r"\1", d).replace(".", "")          # noqa: E731 (2.500 and 2.5 are one number)
    known = {flat(d) for d in re.findall(r'"(M[^"]+)"', app)}
    assert len(known) > 20
    assert [n for n, d in pb.ICONS.items() if flat(d) not in known] == []
    for name, _ in {(i, t) for _, i, t in pb._RULES}:
        assert name in pb.ICONS
    for tint in {t for _, _, t in pb._RULES}:
        assert f"[data-tint={tint}]" in pb.STYLE


def test_a_heading_and_what_follows_it_stand_in_one_card_and_nothing_is_lost():
    body = ('<h1>A</h1><p>lead</p><h2>One</h2><p>a</p><div class="tbl"><table><tr><td>1</td></tr></table></div><h2>Two</h2><p>b<br>c</p>'
            '<section class="card"><h2>Own</h2></section><div class="ctas"><a class="btn" href="/x">Go</a></div><p data-source>Source</p>')
    out = pb.boxed(body)
    assert out.count('<section class="kb-card">') == 2 and '<section class="kb-card"><h2>One</h2>' in out
    assert "<p>b<br>c</p></section><section class=\"card\"><h2>Own</h2></section><div class=\"ctas\">" in out        # a card of its own, buttons and the source stay outside
    assert out.replace('<section class="kb-card">', "").replace("</p></section>", "</p>").replace("</div></section>", "</div>") == body


def test_a_page_whose_tags_do_not_match_is_left_as_it_was():
    for body in ("<h2>One</h2><div><p>a</p>", "<h2>One</h2></div>", "<h1>No heading of a part</h1>"):
        assert pb.boxed(body) == body


def test_every_row_of_boxes_is_full():
    for n in range(1, 14):
        for most in (2, 3, 4):
            s = pb.spans(n, most)
            assert len(s) == n and sum(s) % 12 == 0 and min(s) >= 12 // most
            at = 0
            for x in s:
                at += x
                assert at <= 12
                at = 0 if at == 12 else at
            assert at == 0
    assert pb.spans(0) == []


def test_a_box_keeps_what_it_holds_in_the_page_and_a_part_that_opens_is_the_same_box():
    b = pb.box("Dividend history", "<p>All of it</p>", note="Each one", group="g", heading="h3")
    assert b.startswith('<details class="kbx" name=g><summary>') and "<h3>Dividend history</h3>" in b and "<p>All of it</p>" in b and " open" not in b
    got = pb.opened('<details class="how card" data-method><summary>How this page is made</summary><p>Words</p></details>')
    assert '<details class="kbx how" data-method><summary>' in got and "<b>How this page is made</b>" in got and '<div class="kb-pane"><p>Words</p></div></details>' in got


def test_one_thing_has_one_icon():
    assert pb.icon_for("Dividend yield") == pb.icon_for("Latest dividend") == ("coins", "green")
    assert pb.icon_for("Something else") == ("list", "grey")


def test_the_menu_shows_where_the_visitor_is():
    html = sp._page(sp._head("T", "D", "https://x.test/themes"), None, "<h1>T</h1>", src="theme")
    assert html.count('<a href="/themes" aria-current=true>') == 2 == html.count("aria-current=true")      # the row, and the phone's menu


def test_a_charts_bars_keep_their_own_look_and_a_box_has_one_arrow():
    """30 Dec 2026: the blog's search row was named "bar" like the bars of its charts, so every bar was laid out as a row and drew nothing; and a post's own
    "How these figures were worked out" had the box's arrow and the old one with "Show" beside it."""
    from app import blog_pages
    css = re.sub(r"/\*.*?\*/", "", Path(blog_pages.__file__).read_text(encoding="utf-8"), flags=re.S)
    for name in ("bar", "track", "seg", "zero"):
        assert not re.search(r"(?:^|[},])\s*\." + name + r"[ {,]", css, re.M), f"a bare .{name} rule reaches the charts"
    assert ".kbx.how>summary::before,.kbx.how>summary::after{content:none}" in pb.STYLE
