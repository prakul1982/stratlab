"""Per-stage versions of the company engine (company plan 3.1). A stage's artifacts are keyed by its version (`key`, through the theme engine's
hashing.stage_key), so a bump makes every artifact of that stage, and of every stage that reads it, a new key. Bump a stage only when what
it produces changes, and say why in CHANGELOG.md beside this file (never in a comment here): tests/company_engine checks that the changelog
names every current version.

The stages are the company's own, never the theme engine's: a theme stage bump moves no company key, and a company bump no theme key (the
kinds and the stage names are prefixed "company:")."""
from pathlib import Path

from ..theme_engine import hashing

ENGINE_VERSION = "company-0.5.0"
CHANGELOG = Path(__file__).with_name("CHANGELOG.md")
KIND_PREFIX = "engine:company:"

COMPANY_STAGE_VERSION = {
    "identity": 10,        # A: header, lens family with evidence, theme links, peer set
    "figures": 14,        # B: long statements, quarters, ownership, trades, events, sector KPIs, segments, business read, prices
    "model": 14,           # C: ratios and growth once, peer aggregates, valuation history, family baselines
    "flags": 6,           # D: the filings checks and the cover's findings
    "narrative": 9,       # E: figure-free titles with slots, the company's own-words line
    "docspec": 23,        # F: the company deck's and web page's DocSpecs
    "layout": 9,          # G: pages, scenes and files (the theme engine's layout and renderers)
    "gates": 10,           # H: K, X and S checks with the reused C, N, L, D and F checks, grades
}


def version(stage: str) -> int:
    """A stage's current version; an unknown stage is an error (a typo would otherwise key artifacts under version 0)."""
    return COMPANY_STAGE_VERSION[stage]


def key(stage: str, input_hashes) -> str:
    """The key of a company stage's artifact: hashing.stage_key of "company:<stage>" at its current version over the sorted input hashes."""
    return hashing.stage_key("company:" + stage, version(stage), input_hashes)


def kind(stage: str) -> str:
    """The shared store's kind a company stage's artifacts are kept under ("engine:company:<stage>")."""
    version(stage)
    return KIND_PREFIX + stage


def changelog_names_every_version() -> list[str]:
    """The stages whose current version CHANGELOG.md does not name (as "<stage> <version>"); empty when it names them all."""
    text = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.exists() else ""
    return [s for s, v in COMPANY_STAGE_VERSION.items() if f"{s} {v}" not in text]
