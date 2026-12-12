"""Per-stage versions (plan section 6). A stage's artifacts are keyed by its version (hashing.stage_key), so a bump makes every artifact of that
stage, and of every stage that reads it, a new key. Bump a stage only when what it produces changes, and say why in CHANGELOG.md beside this
file (never in a comment here): tests/theme_engine checks that the changelog names every current version.

These replace v1's RULES, DIVE_TEXT, THEME_DECK_VERSION, GUIDE_VERSION, PRIMER_VERSION, PLACE_CARRY, EARLIER_MAX and the dive and deck keys
for themes built by the engine; v1's constants keep serving v1 until release 3 removes them."""
from pathlib import Path

ENGINE_VERSION = "2.0.0-r3"
CHANGELOG = Path(__file__).with_name("CHANGELOG.md")

STAGE_VERSION = {
    "universe": 1,        # A: candidates and recall (builder A)
    "membership": 3,      # A: layers, classification, verification, roles (builder A)
    "figures": 2,         # B: one company's figures from its stored pieces
    "model": 1,           # C: the theme model and its aggregates
    "gates": 1,           # H: membership and figures gates, grades
    "compat": 1,          # the v1 view built from a model (release 1 bridge)
    "lens": 2,            # D: the lens library (release 3)
    "narrative": 2,       # E (release 2)
    "docspec": 2,         # F (release 2)
    "layout": 2,          # G (release 2)
}


def version(stage: str) -> int:
    """A stage's current version; an unknown stage is an error (a typo would otherwise key artifacts under version 0)."""
    return STAGE_VERSION[stage]


def changelog_names_every_version() -> list[str]:
    """The stages whose current version CHANGELOG.md does not name (as "<stage> <version>"); empty when it names them all."""
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else ""
    return [s for s, v in STAGE_VERSION.items() if f"{s} {v}" not in text]
