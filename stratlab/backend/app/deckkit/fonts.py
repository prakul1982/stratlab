"""The PDF fonts (rm199: moved unchanged from deck.py): `_fonts()` registers them once; the tax, ITR and newsletter PDFs use them."""
from __future__ import annotations

import os

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fonts")


_fonts_ready = False


_cover: dict = {}


def _fonts():
    """The PDF fonts, registered once. Body, Body-Bold and Head are DejaVu (every script, the rupee sign), as the other PDFs (the brief, the
    tax and ITR exports) use them; the decks draw in the app's Fraunces and IBM Plex Sans (Deck*), falling back to DejaVu for text those
    don't cover. Headings are measured with DejaVu Serif, wider than both Fraunces and PowerPoint's Georgia."""
    global _fonts_ready
    if _fonts_ready:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for name, f in (("Body", "DejaVuSans.ttf"), ("Body-Bold", "DejaVuSans-Bold.ttf"), ("Head", "DejaVuSerif.ttf"),
                    ("Deck", "IBMPlexSans-Regular.ttf"), ("Deck-Bold", "IBMPlexSans-SemiBold.ttf"), ("DeckHead", "Fraunces-SemiBold.ttf")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, f)))
        _cover[name] = set(pdfmetrics.getFont(name).face.charToGlyph)
    _fonts_ready = True
