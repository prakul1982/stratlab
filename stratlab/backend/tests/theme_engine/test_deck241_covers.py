"""deck241: each kind of deck may have a cover drawing of its own (files.COVERS); the plain cover is the fallback."""
from __future__ import annotations

import pytest

from app.theme_engine import files

SPEC = {"kind": "test_kind", "header": {"name": "Defence", "region": "IN", "built_at": {"text": "11 Dec 2026"}},
        "sections": [{"id": "cover", "title": "Defence", "headline_spans": [{"text": "Forty companies"}], "blocks": [
            {"kind": "kpi_tiles", "meta": {"tiles": [{"label": "Companies counted", "value": {"text": "43"}}]}}]}]}


@pytest.fixture
def kind():
    yield "test_kind"
    files.COVERS.pop("test_kind", None)


def _words(sc) -> str:
    return files.page_text(sc)


def test_a_kind_without_a_drawing_gets_the_plain_cover(kind):
    sc = files.cover_page(SPEC)
    assert sc.meta["page_kind"] == "cover"
    assert _words(sc) == _words(files.plain_cover(SPEC)) and "Companies counted" in _words(sc)


def test_a_registered_drawing_is_the_cover(kind):
    from app.theme_engine.layout import tokens as tk
    from app.theme_engine.layout.scene import Scene

    def draw(spec, facts):
        sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="cover", bg=tk.C["dark"])
        sc.text(1, 1, 8, f"{facts['name']}: {facts['tiles'][0][1]}", 20, color=tk.C["on_dark"])
        return sc
    files.register_cover(kind, draw)
    sc = files.cover_page(SPEC)
    assert _words(sc) == "Defence: 43" and sc.meta["page_kind"] == "cover" and sc.meta["section"] == "cover"


@pytest.mark.parametrize("draw", [lambda spec, facts: None, lambda spec, facts: 1 / 0])
def test_nothing_to_draw_or_an_error_gives_the_plain_cover(kind, draw):
    files.register_cover(kind, draw)
    assert _words(files.cover_page(SPEC)) == _words(files.plain_cover(SPEC))
