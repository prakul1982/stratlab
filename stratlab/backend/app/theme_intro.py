"""A theme's plain-English intro (fill107, owner 2 Dec: "better plain-English intros for every theme page"): two or three sentences written
by AI from the theme's stored facts only (its own description, the point it converges on, its layers and a few of each layer's checked
companies), kept for everyone and shown at the top of the theme on its public page and in the app, in place of the map's own summary.

Checked before it is kept, never after: the newsletter's facts-only check (no advice, forecast or hype word, no ticker-like word and no
number that isn't in the stored snapshot: newsletter.write.grounded), the public posts' advice and promotion words (social_post.lint), two or
three whole sentences, no markdown. An intro that fails is not kept; the page keeps today's text.

An intro is tied to the snapshot it was written from (a short hash of it): once the theme's map changes (other layers, other companies), the
kept intro no longer matches and the page goes back to today's text until the intro is written again. Nothing here runs on its own: the
owner's "Fill the site" run (ai_fill.py) writes them. Kept in the shared store under "theme:intro" (computed.py, Admin -> Decks and library)."""
from __future__ import annotations

import hashlib
import json
import re
import time

from . import computed
from .intel.net import TTLCache

KIND = "theme:intro"
VERSION = 1                 # the snapshot's shape and the checks: a new version writes every intro again
EXAMPLES = 3                # checked companies named per layer in the snapshot
MAX_LAYERS = 12
MIN_CHARS, MAX_CHARS = 80, 700
_mem = TTLCache(max_items=600)
MEM_FOR = 600

SYSTEM = """You write the short introduction at the top of a public page about one investment theme on StratLab, a research tool.
Given FACTS about the theme (its own description, what it converges on, the layers of its value chain and a few listed companies in each),
return ONLY this JSON: {"intro": "2-3 sentences"}.
The intro says, in plain English a first-time reader understands, what the theme is about, how its value chain runs from one end to the
other, and which kinds of listed companies sit in it, naming at most three of the companies the FACTS list.
Rules:
- Use ONLY the FACTS. No figure of any kind unless the FACTS give it: no market sizes, growth rates, shares, counts or years of your own.
- Facts only, never advice: no buy, sell, hold, accumulate or avoid; no targets, outlook, forecasts, expectations or predictions; no
  "opportunity", "upside", "bullish", "bearish", "undervalued", "cheap", "hot" or "picks"; never say what a price may do.
- Write to the reader about the theme, never about this message: no "FACTS", "the data provided" or "JSON".
- No markdown, no emojis, no bullet points. Two or three whole sentences."""


def _market(region: str) -> str:
    return {"IN": "India", "US": "the US"}.get(region, region)


def snapshot(region: str, name: str, p: dict) -> dict:
    """The stored facts an intro is written from and checked against: from the theme's stored read alone (no AI, no source call)."""
    from .public_themes import public_layers
    from .share import public_words
    layers = []
    for x in public_layers(p)[:MAX_LAYERS]:
        names = [public_words(c.get("name") or c.get("ticker"), 80) for c in x["companies"][:EXAMPLES]]
        layers.append({"layer": x["name"], "example_companies": [n for n in names if n]})
    return {"theme": public_words(p.get("sector") or name, 80) or name, "market": _market(region),
            "description": public_words(p.get("summary"), 700), "converges_on": public_words(p.get("core"), 200), "layers": layers}


def fingerprint(snap: dict) -> str:
    return hashlib.sha1(json.dumps([VERSION, snap], sort_keys=True, ensure_ascii=False).encode(), usedforsecurity=False).hexdigest()[:16]


_SENTENCES = re.compile(r"[^.!?]+[.!?]+(?=\s|$)")
_MARKUP = re.compile(r"[*#_`<>\[\]|]|https?://")


def problem(text: str, snap: dict) -> str | None:
    """Why an intro can't be kept (None when it can): the banned-words and number-trace checks against the snapshot, and its shape."""
    from .newsletter import write
    from .social_post import lint
    t = " ".join(str(text or "").split())
    if not (MIN_CHARS <= len(t) <= MAX_CHARS):
        return f"{len(t)} characters, not {MIN_CHARS}-{MAX_CHARS}"
    if _MARKUP.search(t):
        return "markup or a link"
    n = len(_SENTENCES.findall(t))
    if n < 2 or n > 3 or not re.search(r"[.!?]$", t):
        return f"{n} whole sentences, not 2-3"
    words = lint(t)
    if words or write.banned(t):
        return "advice or promotion words" + (f" ({', '.join(words[:3])})" if words else "")
    if not write.grounded(t, snap):
        return "a figure or name that isn't in the theme's stored facts"
    return None


def stored(region: str, name: str) -> dict | None:
    """The kept intro record ({"text", "hash", "at", "v"}) or None (memory first, then the shared store)."""
    k = (region, name)
    hit = _mem.get(k)
    if hit is not None:
        return hit or None
    e = computed.get(KIND, [region, name], count=False)
    v = (e or {}).get("value")
    rec = v if isinstance(v, dict) and v.get("text") else None
    _mem.set(k, rec or {}, MEM_FOR)
    return rec


def current(region: str, name: str, p: dict | None) -> str | None:
    """The intro a page shows for this theme now: the kept one when it was written from the theme's map as it is (same snapshot) and still
    passes the checks; None otherwise (the page then shows today's text)."""
    if not isinstance(p, dict) or not name:
        return None
    try:
        rec = stored(region, name)
        if not rec:
            return None
        snap = snapshot(region, name, p)
        if rec.get("hash") != fingerprint(snap) or problem(rec["text"], snap):
            return None
        return rec["text"]
    except Exception as e:                      # an intro is never worth a broken page
        print("theme intro: not read:", type(e).__name__, str(e)[:100])
        return None


def due(region: str, name: str, p: dict) -> bool:
    """Whether this theme needs an intro written: none kept, or the kept one was written from another map (the theme changed)."""
    rec = stored(region, name)
    return not rec or rec.get("hash") != fingerprint(snapshot(region, name, p))


def keep(region: str, name: str, text: str, snap: dict) -> dict | None:
    rec = {"text": " ".join(text.split()), "hash": fingerprint(snap), "at": time.time(), "v": VERSION}
    got = computed.put(KIND, [region, name], rec, label=name, region=region)
    _mem.set((region, name), rec if got else {}, MEM_FOR)
    return rec if got else None


def write(region: str, name: str, p: dict, tries: int = 2) -> dict:
    """Ask for the intro (through the app's AI client, whichever provider the caller allows) and keep it when it passes the checks.
    Returns {"result": "written" | "same" | "failed", "why"}; AI errors (busy, out of credit) are raised for the caller to handle."""
    from .ai_providers import complete, extract_json
    snap = snapshot(region, name, p)
    if not snap["layers"] and not snap["description"]:
        return {"result": "failed", "why": "the theme has no checked layers or description to write from"}
    rec = stored(region, name)
    if rec and rec.get("hash") == fingerprint(snap):
        return {"result": "same", "why": ""}
    why = ""
    for _ in range(max(1, tries)):
        out = extract_json(complete(SYSTEM, "FACTS:\n" + json.dumps(snap, ensure_ascii=False), max_tokens=600, kind="research"))
        text = " ".join(str(out.get("intro") or "").split())
        why = problem(text, snap) or ""
        if not why:
            kept = keep(region, name, text, snap)
            return {"result": "written", "why": ""} if kept else {"result": "failed", "why": "the shared store didn't keep it"}
    return {"result": "failed", "why": why}


def clear_memory():
    _mem.clear()
