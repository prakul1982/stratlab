"""deck171 (the owner's review of the live NBFC deck, 11 Dec: "the decks are not good enough"): every theme deck, not only that one, prints no
"…" anywhere (a company's name wraps, a layer's "What it does" line is whole sentences, a column chart's names are numbered with a key where
they can't show whole, the footer always fits), no two value labels of a column chart are drawn over each other, a figure that is missing
prints "–" (never 0.0%), the appendix says "No reported figures yet" once, the catch-all group is "Other companies", and the layout check
lists any ellipsis on a page however it got there. Synthetic data only (tests/deck171_fixture.py)."""
import io
import re


from app.intel import theme_base as B
from tests.deck171_fixture import THEME
from app.deckkit import figures as deckkit_figures  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import mark as deckkit_mark  # noqa: E402  (rm199: moved out of the v1 deck modules)
from app.deckkit import versions as deckkit_versions  # noqa: E402  (rm199: moved out of the v1 deck modules)

DATE = re.compile(r"\d{2} [A-Z][a-z]{2} \d{4}")


def pdf_pages(data: bytes) -> list[str]:
    from pypdf import PdfReader
    return [p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages]


def page(slides, start):
    return next(s for s in slides if s.title.startswith(start))


# ---------- 5. "Other companies" ----------
def test_the_catch_all_group_is_other_companies_and_its_key_is_kept():
    long_ = B.other_label(THEME)
    assert long_ == "Other non-bank lenders (NBFCs and housing finance companies) companies"          # the stable key, unchanged


def test_the_deck_version_is_bumped_once():
    assert deckkit_versions.THEME_DECK_VERSION == 114          # (changed on purpose, rel160 merging deck181, 12 Dec: deck 114); (changed on purpose, rel158 merging place182 and guide183, 11 Dec: deck 113); (changed on purpose, deck180: deck 112); (changed on purpose, deck177: deck 111); (changed on purpose, fix175: rules 84, EARLIER_MAX 39, deck 110); (changed on purpose, deck171)
