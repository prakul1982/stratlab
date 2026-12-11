"""deck119 (LIVE20A-011): the recall pass for a theme's membership. Two sources of must-consider companies:

1. index / ETF lists stored as data (app/data/must_consider.json), matched to a theme by region and name;
2. segment disclosure: a company with at least SEGMENT_MIN_PCT of revenue in a segment that says the theme's words (theme_data.theme_segment's
   rule, over the companies whose segments are stored).

A must-consider company missing from the theme's map is (a) added to the map's candidates on the next run (with_must: the deck pipeline then
reads its words and checks it like any other candidate) and (b) reported (missing_report: kept with the dive, listed in Admin -> Library).
Facts only: it says a company is on a list or discloses the share, never that it belongs."""
from __future__ import annotations

import json
import re
from pathlib import Path

SEGMENT_MIN_PCT = 25.0
SCAN_MAX = 1500          # the most stored companies read for the segment pass in one run (bounded work, stored data only)
_FILE = Path(__file__).resolve().parent.parent / "data" / "must_consider.json"
_CACHE: dict = {}


def lists() -> list[dict]:
    if "lists" not in _CACHE:
        try:
            _CACHE["lists"] = json.loads(_FILE.read_text(encoding="utf-8")).get("lists") or []
        except Exception:
            _CACHE["lists"] = []
    return _CACHE["lists"]


def must_for(region: str, theme: str) -> list[dict]:
    """[{symbol, name, source, why}] the stored lists name for this theme (region and theme name matched), each symbol once."""
    out, seen = [], set()
    for lst in lists():
        if lst.get("region") != region or not re.search(str(lst.get("theme") or "$^"), str(theme or ""), re.I):
            continue
        for c in lst.get("companies") or []:
            s = str(c.get("symbol") or "").upper()
            if s and s not in seen:
                seen.add(s)
                out.append({"symbol": s, "name": c.get("name") or s, "source": lst.get("source") or lst.get("id") or "",
                            "why": "on a stored index/ETF must-consider list"})
    return out


def segment_recall(words: set, pool, min_pct: float = SEGMENT_MIN_PCT) -> list[dict]:
    """[{symbol, name, segment, pct, why}] for each company of `pool` (iterable of (symbol, name, segments)) one of whose reported segments
    says the theme's `words` (theme_data.theme_segment) with at least `min_pct` of revenue; largest share first."""
    from .theme_base import kind_stems
    from .theme_data import theme_segment
    words = set(words) | kind_stems(" ".join(words))          # a segment name is read with kind_stems: the theme's words in that form too
    out = []
    for sym, name, segs in pool:
        seg = theme_segment(segs, words)
        if seg and seg["pct"] >= min_pct:
            out.append({"symbol": str(sym).upper(), "name": name or sym, "segment": seg["name"], "pct": seg["pct"],
                        "why": f"{seg['pct']:g}% of revenue in its “{seg['name']}” segment"})
    return sorted(out, key=lambda x: -x["pct"])


def stored_pool(region: str, symbols, limit: int = SCAN_MAX):
    """(symbol, name, segments) for up to `limit` symbols whose business segments are stored (stored reads only)."""
    from .. import deepdive
    n = 0
    for s in symbols:
        if n >= limit:
            break
        n += 1
        try:
            d = (deepdive.stored(s) or {})
            segs = (d.get("business") or {}).get("segments")
        except Exception:
            continue
        if segs:
            yield s, (d.get("name") or s), segs


def wanted(region: str, theme: str, words: set, pool=None) -> list[dict]:
    """Every must-consider company for a theme: the stored lists' and the segment pass's (pool given), one entry per symbol."""
    got = {x["symbol"]: x for x in must_for(region, theme)}
    for x in segment_recall(words, pool or ()):
        got.setdefault(x["symbol"], {"symbol": x["symbol"], "name": x["name"], "source": "segment disclosure", "why": x["why"]})
    return list(got.values())


def recall_words(theme: str, sector: str = "") -> set[str]:
    """deck167 (the owner's NBFC deck, 11 Dec: BHEL, a maker of power plant equipment, added to "Non-bank lenders" on its "Power" segment,
    which shared "power" with the layer "Infrastructure and power financing"): the words a segment must say to be recalled are the theme's
    own name's (and its sector's), never a layer's, whose other words ("power" of "power financing") name what the layer serves; a word the
    name negates ("bank" of "Non-bank") is none of them."""
    from .theme_base import NEGATORS, _stems, negated_words
    return _stems(f"{theme} {sector}") - _stems(" ".join(negated_words(theme))) - _stems(" ".join(NEGATORS))


def missing_report(region: str, theme: str, members, words: set | None = None, pool=None) -> list[dict]:
    """The must-consider companies of the theme that are in none of its map's layers (`members`: the map's symbols)."""
    have = {str(s).upper() for s in members}
    return [x for x in wanted(region, theme, words or set(), pool) if x["symbol"] not in have]


def with_must(region: str, theme: str, out: dict, words: set | None = None, pool=None) -> dict:
    """The map `out` with each missing must-consider company added as a candidate of its first layer of official industries (else its first
    layer): {"ticker", "name", "base": True, "must": why}, so the placement and the membership checks read it on this run. A map with
    no layers is returned as it is."""
    layers = out.get("value_chain") or []
    if not layers:
        return out
    have = {str(c.get("ticker") or "").upper() for v in layers for c in v.get("companies") or []}
    have |= {str(c.get("ticker") or "").upper() for v in out.get("sub_themes") or [] for c in v.get("companies") or []}
    miss = [x for x in wanted(region, theme, words or set(), pool) if x["symbol"] not in have]
    if not miss:
        return out
    k = next((i for i, v in enumerate(layers) if v.get("official")), 0)
    layers = [dict(v) for v in layers]
    layers[k]["companies"] = list(layers[k].get("companies") or []) + [
        {"ticker": x["symbol"], "name": x["name"], "base": True, "must": x["why"]} for x in miss]
    return {**out, "value_chain": layers, "must_added": [x["symbol"] for x in miss]}
