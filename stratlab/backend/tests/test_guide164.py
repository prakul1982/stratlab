"""guide164 (the owner, 10-11 Dec: "if someone who doesn't know anything about NBFC can get a brief about what it is and side by side learn
what the industry is and how it works ... make 2 separate decks, one of the analysis and one of how the industry works ... infographics"):
the theme's second deck, "How the industry works" (app/guide_deck.py). Built for an Indian lender theme, an Indian manufacturing theme, a US
theme, a tiny two-company theme and the shared fixture theme: every page passes the analysis deck's gates (no advice word, no ellipsis, no
headline figure the pages don't show, no median of fewer than three companies, nothing cut), the step flow is the kind of business's own,
every page carries a picture, the route sends a PDF counted as the theme's one deck of the month, and the analysis deck is unchanged."""
import re


from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)


ADVICE = re.compile(r"\b(?:buy|sell|hold|target|recommend|undervalued|overvalued|cheap|expensive|attractive|outperform|forecast|expect|likely|"
                    r"good stock|bad stock|should)\b", re.I)
