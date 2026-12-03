"""Draft weekly theme articles written by AI from a theme's stored public figures (fill107, owner 2 Dec), for the owner to read and approve.

Each draft is a research post on the public blog (blog.py) stored HIDDEN: published false (it answers 404 until the owner publishes it in
Admin -> Blog) and indexable false (noindex, out of the blog's list, sitemap and feed even once published). Nothing here publishes.

Written from the theme's public page view (public_themes.view: its layers, checked companies, their market values and latest reported
revenue as stored), never from a figure the model brings: every sentence is held to the newsletter's facts-only check (no advice, forecast
or hype word, no number or ticker-like word that isn't in the stored figures: newsletter.write.grounded) and the public posts' advice and
promotion words (social_post.lint); a sentence that fails is left out, and a draft with too little left isn't stored.

Shared format (for the merge with lane auto105's weekly_article.py, which writes its weekly post from the theme posts' figures without AI):
the same blog row, kind "research", slug "<PREFIX><theme slug>-<in|us>-<ISO week>", hidden as above. One draft per theme per week; a second
run in the same week leaves it as it is."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

PREFIX = "ai-week-"
MAX_PARAS = 5
MIN_PARAS = 2

SYSTEM = """You write a short weekly article for the public blog of StratLab, a research tool, about one investment theme.
Given FACTS (the theme's layers of its value chain, the listed companies checked into each, with their market value and latest reported
revenue as stored), return ONLY this JSON:
{"title": "under 90 characters", "summary": "one sentence under 250 characters",
 "paragraphs": ["3-5 short paragraphs of 2-3 sentences each"]}
What to write: what the theme covers, how its value chain runs, which companies are the largest in each layer by the market values given,
and how the layers compare in size, using the figures exactly as the FACTS write them.
Rules:
- Use ONLY the FACTS. Every number you write must be one the FACTS give, copied as written. No sums, averages, growth rates or shares of
  your own. No company that isn't in the FACTS.
- Facts only, never advice: no buy, sell, hold, accumulate or avoid; no targets, outlook, forecasts, expectations or predictions; no
  "opportunity", "upside", "bullish", "bearish", "undervalued", "cheap", "hot", "picks"; never say what a price may do.
- Write to the reader, never about this message: no "FACTS", "the data provided" or "JSON". No markdown, no emojis."""


def week(now: datetime | None = None) -> str:
    y, w, _ = (now or datetime.now(timezone.utc)).isocalendar()
    return f"{y}-w{w:02d}"


def slug_for(entry: dict, now: datetime | None = None) -> str:
    return f"{PREFIX}{entry['slug']}-{entry['region'].lower()}-{week(now)}"[:90]


def figures(v: dict) -> dict:
    """The stored figures a draft is written from and checked against: the theme's public page view, trimmed."""
    return {"theme": v.get("label"), "market": "India" if v.get("region") == "IN" else "the US", "companies_listed": v.get("members"),
            "market_values_at_close": v.get("prices"), "description": v.get("summary"),
            "layers": [{"layer": x["name"], "companies": [{"name": c["name"], "market_value": c.get("cap"), "revenue": c.get("revenue"),
                                                            "revenue_year": c.get("year")} for c in x["companies"][:6]]}
                       for x in v.get("layers") or []][:10]}


def _ok(text: str, facts: dict) -> bool:
    from .newsletter import write
    from .social_post import lint
    t = " ".join(str(text or "").split())
    return bool(t) and not lint(t) and write.grounded(t, facts) and not re.search(r"[*#`<>]|https?://", t)


def _sentences_ok(text: str, facts: dict) -> str:
    """The paragraph with every sentence that fails the checks left out."""
    parts = re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split()))
    return " ".join(x for x in parts if x and _ok(x, facts)).strip()


def exists(slug: str) -> bool:
    from . import blog
    try:
        return blog.get(slug) is not None
    except Exception:
        return False


def write(entry: dict, p: dict, now: datetime | None = None) -> dict:
    """Write and store one theme's draft for this week. {"result": "written" | "same" | "failed", "slug", "why"}; AI errors are raised."""
    from . import blog, public_themes
    from .ai_providers import complete, extract_json
    slug = slug_for(entry, now)
    if exists(slug):
        return {"result": "same", "slug": slug, "why": ""}
    v = public_themes.view(entry, p)
    facts = figures(v)
    if not facts["layers"]:
        return {"result": "failed", "slug": slug, "why": "no checked companies to write about"}
    out = extract_json(complete(SYSTEM, "FACTS:\n" + json.dumps(facts, ensure_ascii=False), max_tokens=1800, kind="research"))
    title, summary = " ".join(str(out.get("title") or "").split())[:120], " ".join(str(out.get("summary") or "").split())[:300]
    paras = [x for x in (_sentences_ok(t, facts) for t in (out.get("paragraphs") or [])[:MAX_PARAS] if isinstance(t, str)) if len(x) > 40]
    if not _ok(title, facts) or not _ok(summary, facts) or len(paras) < MIN_PARAS:
        return {"result": "failed", "slug": slug, "why": "the draft didn't hold up against the theme's stored figures"}
    page = public_themes.path(entry["region"], entry["slug"])
    blocks = [{"t": "p", "text": t} for t in paras]
    blocks.append({"t": "p", "text": ["Every company and figure here is from the theme's page: ", {"a": f"{v.get('label')} on StratLab", "href": page}, "."]})
    blocks.append({"t": "note", "text": "Draft written by AI from StratLab's stored figures and checked against them. Facts only, not investment advice."})
    post = {"slug": slug, "kind": "research", "market": entry["region"], "title": title, "summary": summary, "blocks": blocks,
            "published": False, "indexable": False}
    from .blog_research import advice_words
    if advice_words(post):
        return {"result": "failed", "slug": slug, "why": "advice wording"}
    blog.upsert_research(post)
    return {"result": "written", "slug": slug, "why": ""}
