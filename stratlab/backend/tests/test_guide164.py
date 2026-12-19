"""guide164 (the owner, 10-11 Dec: "if someone who doesn't know anything about NBFC can get a brief about what it is and side by side learn
what the industry is and how it works ... make 2 separate decks, one of the analysis and one of how the industry works ... infographics"):
the theme's second deck, "How the industry works" (app/guide_deck.py). Built for an Indian lender theme, an Indian manufacturing theme, a US
theme, a tiny two-company theme and the shared fixture theme: every page passes the analysis deck's gates (no advice word, no ellipsis, no
headline figure the pages don't show, no median of fewer than three companies, nothing cut), the step flow is the kind of business's own,
every page carries a picture, the route sends a PDF counted as the theme's one deck of the month, and the analysis deck is unchanged."""
import io
import re

import pytest

from tests.fake_theme_structures import _in, _theme, chemicals_in, retail_us
from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from tests.test_export import texts
from tests.test_theme1 import facts
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


ADVICE = re.compile(r"\b(?:buy|sell|hold|target|recommend|undervalued|overvalued|cheap|expensive|attractive|outperform|forecast|expect|likely|"
                    r"good stock|bad stock|should)\b", re.I)


def ratio_tiles(slides):
    s = next((s for s in slides if s.title == "The numbers that matter here"), None)
    return [it for b in (s.blocks if s else []) if b["kind"] == "stats" for it in b["items"]]

