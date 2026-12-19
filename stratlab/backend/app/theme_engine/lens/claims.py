"""D: the tailwinds and risks every document shows (plan D10, RC13: deck and guide chose them differently, with no balance rule and no
source filter). One selection, read by the analysis deck, the guide and the page alike, and by docs/refs.py for the counts they print
("claims:tailwinds", "claims:risks", C4).

`select(claims, today)` -> (tailwinds, risks), the same rule as v1's deck page and guide (deck.py "Tailwinds and risks", guide_deck.claims_shown):
- those with a dated source first, each list otherwise kept in the map's order;
- every one when neither list is longer than EACH;
- else as many risks as tailwinds, EACH at most (all of the one list the map has, when it has no other: up to EACH).
Before that, each claim is checked (rules are data, never per theme):
- N6: a claim that names a scheme that has ended (superseded.json, on or after its end) or says in its own words that it has ended
  (guide_primer.rule_ended) is left out;
- N5: a dated source is cited only when its outlet is on the allowlist (sources.json); a claim whose source is not is shown as general
  background (its source not cited), never left out for it;
- a claim with no words, or with a placeholder or cut text (N3), is left out.
`review` returns the same selection with what was left out and why, the dated counts and the balance check (N7)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from ..contracts import Claims

EACH = 4                                         # tailwinds and risks shown at most, each (v1 CLAIMS_EACH)
HERE = Path(__file__).parent


@lru_cache(maxsize=1)
def _sources() -> tuple[frozenset, tuple]:
    d = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    return frozenset(_outlet_key(x) for x in d["outlets"]), tuple(d["domains"])


@lru_cache(maxsize=1)
def superseded() -> tuple[dict, ...]:
    """The schemes that have ended (superseded.json), each with its pattern compiled."""
    d = json.loads((HERE / "superseded.json").read_text(encoding="utf-8"))
    return tuple({**s, "re": re.compile(s["pattern"], re.I)} for s in d["schemes"])


def _outlet_key(name) -> str:
    t = re.sub(r"\s+", " ", str(name or "").lower()).strip()
    t = re.sub(r"^the ", "", t)
    t = re.sub(r"\.(?:com|in|co\.in|org)$", "", t)
    return t


def allowed_source(src: dict | None) -> bool:
    """N5: whether a claim's source may be cited: its outlet or its URL's host is on the allowlist, or it is a company's own newsroom."""
    if not isinstance(src, dict):
        return False
    outlets, domains = _sources()
    name = str(src.get("outlet") or "")
    key = _outlet_key(name)
    raw = name.strip().lower()
    if key and (key in outlets or "the " + key in outlets):
        return True
    host = (urlparse(str(src.get("url") or "")).hostname or "").lower()
    if not host and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", raw):
        host = raw                                 # an outlet given as its host ("bfsi.economictimes.indiatimes.com")
    if host and any(host == d or host.endswith("." + d) for d in domains):
        return True
    return bool(re.search(r"\b(?:newsroom|press release|investor relations)\b", name, re.I))


def ended_scheme(text: str, today: date | None = None, region: str = "") -> dict | None:
    """N6: the scheme an ended rule names in `text` (superseded.json, ended before `today`), or None."""
    today = today or date.today()
    for s in superseded():
        if region and s.get("region") and s["region"] != region:
            continue
        if s["re"].search(str(text or "")) and date.fromisoformat(s["ended"]) < today:
            return s
    return None


def _ended(text: str, today: date | None, region: str) -> str | None:
    from ...deckkit import primer as guide_primer
    s = ended_scheme(text, today, region)
    if s:
        return f"names a scheme that has ended: {s['name']}" + (f" (replaced by {s['replaced_by']})" if s.get("replaced_by") else "")
    if guide_primer._ENDED.search(str(text or "")):
        return "says it has ended"
    return None


def dated(c: dict) -> bool:
    """A claim shown with a dated source (v1: status "current" with a source)."""
    return c.get("status") == "current" and bool(c.get("source"))


def clean(c, today: date | None = None, region: str = "") -> tuple[dict | None, str]:
    """(the claim as the documents show it, "") or (None, why it is left out). A source not on the allowlist is dropped from the claim."""
    from ..narrative.text import placeholder
    if not isinstance(c, dict):
        return None, "not a claim"
    text = re.sub(r"\s+", " ", str(c.get("text") or "")).strip()
    if not text:
        return None, "no words"
    if w := placeholder(text):
        return None, w
    from ..narrative.text import figure_free, split_sentences
    if not figure_free(text):                  # N1: AI words state no figure; the sentences that do are left off
        text = " ".join(x for x in split_sentences(text) if figure_free(x)).strip()
        if not text:
            return None, "states only figures"
    src = c.get("source") if isinstance(c.get("source"), dict) else None
    if w := _ended(text + " " + str(c.get("anchor") or "") + " " + str((src or {}).get("headline") or ""), today, region):
        return None, w
    out = {**c, "text": text}
    if c.get("status") == "current" and src:
        if not allowed_source(src):
            out = {**out, "status": "general", "source": None, "source_dropped": str(src.get("outlet") or src.get("url") or "")}
    elif c.get("status") == "current":
        out = {**out, "status": "general"}
    return out, ""


def _ordered(xs: list[dict]) -> list[dict]:
    return sorted(xs, key=lambda c: not dated(c))          # stable: the map's order within each group


def balanced(tw: list, rk: list) -> tuple[list, list]:
    """v1 claims_shown on lists already cleaned: dated first; all when each list has EACH or fewer; else as many risks as tailwinds, EACH
    at most (up to EACH of the one list when the other is empty)."""
    tw, rk = _ordered(tw), _ordered(rk)
    if len(tw) <= EACH and len(rk) <= EACH:
        return tw, rk
    k = min(EACH, min(len(tw), len(rk)) or EACH)
    return tw[:k], rk[:k]


@dataclass
class Shown:
    tailwinds: list[dict]
    risks: list[dict]
    left_out: list[dict] = field(default_factory=list)       # [{"kind", "text", "why"}]
    of: dict = field(default_factory=dict)                   # {"tailwinds": n, "risks": n} after the checks, before the balance

    @property
    def dated(self) -> int:
        return sum(1 for c in self.tailwinds + self.risks if dated(c))


def review(claims: Claims | dict | None, today: date | None = None, region: str = "") -> Shown:
    if isinstance(claims, dict):
        claims = Claims(tailwinds=list(claims.get("tailwinds") or []), risks=list(claims.get("risks") or []))
    claims = claims or Claims()
    kept: dict[str, list] = {"tailwinds": [], "risks": []}
    out: list[dict] = []
    for kind in ("tailwinds", "risks"):
        for c in getattr(claims, kind):
            got, why = clean(c, today, region)
            if got is None:
                out.append({"kind": kind, "text": str((c or {}).get("text") or "")[:200] if isinstance(c, dict) else "", "why": why})
            else:
                kept[kind].append(got)
    tw, rk = balanced(kept["tailwinds"], kept["risks"])
    shown_ids = {id(c) for c in tw + rk}
    for kind in ("tailwinds", "risks"):
        for c in kept[kind]:
            if id(c) not in shown_ids:
                out.append({"kind": kind, "text": c["text"][:200], "why": "balance: as many risks as tailwinds, at most %d each" % EACH})
    return Shown(tw, rk, out, {"tailwinds": len(kept["tailwinds"]), "risks": len(kept["risks"])})


def day_of(model) -> date:
    """The day a model's documents are made for (its build day): the claims and rules in force are judged on it, so a document is pure in
    its model."""
    try:
        return date.fromisoformat(str(model.header.built_at)[:10])
    except ValueError:
        return date.today()


def for_model(model) -> Shown:
    return review(model.claims, day_of(model), model.header.region)


def select(claims: Claims | dict | None, today: date | None = None, region: str = "") -> tuple[list[dict], list[dict]]:
    """The tailwinds and risks the documents show (see the module's docstring)."""
    s = review(claims, today, region)
    return s.tailwinds, s.risks


def balance_problem(tw: list, rk: list, of: dict) -> str | None:
    """N7 (P1): the shown lists break the rule: more than EACH of one, or unequal when both lists had more to show."""
    if len(tw) > EACH or len(rk) > EACH:
        return f"more than {EACH} of one kind shown"
    if (of.get("tailwinds", 0) > EACH or of.get("risks", 0) > EACH) and of.get("tailwinds") and of.get("risks") and len(tw) != len(rk):
        return f"{len(tw)} tailwinds against {len(rk)} risks"
    return None
