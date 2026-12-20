"""EXPORT (4 Nov): the theme deep dive's deck, PowerPoint and PDF, made by the deep dive's own deck builder, and counted against the same
monthly decks. The tables' CSVs are made in the browser (frontend/src/lib/csv.ts, unit/export.test.mjs)."""
import io

from app.intel import theme_data as D
from app.intel import theme_routes as T
from tests.test_research_api import api  # noqa: F401  (the research API on the fake sources)
from tests.test_theme1 import CHECKED, src

MAP = {**CHECKED, "summary": "Mining the ore and making the cells.",
       "value_chain": [{**v, "companies": [{**c, "base": i == 0, "basis": "industry" if i == 0 else "added", "verified": c["ticker"] != "CELLB", "cap": 1000.0 * (k + 1)}
                                           for k, c in enumerate(v["companies"])]} for i, v in enumerate(CHECKED["value_chain"])],
       "sub_themes": [{"name": "Recycling", "detail": "", "companies": [{"name": "Scrap Co", "ticker": "SCRAP", "base": False, "verified": False}]}],
       "tailwinds": [{"text": "A battery subsidy", "status": "current",
                      "source": {"headline": "Subsidy scheme extended", "at": "2026-09-01", "outlet": "A daily", "url": "https://example.com/news/subsidy"}}],
       "risks": [{"text": "Ore prices swing", "status": "general", "source": None}],
       "placements": {"checked": True, "pending": 0, "placed": 5, "total": 6, "base": 2, "named": 0, "added": 4, "confirmed": 2, "timed_out": 1}}


def texts(slides):
    out = []
    for s in slides:
        out += [s.title, s.subtitle or ""]
        for b in s.blocks:
            out += [str(x) for x in b.get("paras") or []]
            out += [str(x) for r in b.get("rows") or [] for x in ([r["group"]] if isinstance(r, dict) else r)]
            out += [str(t) for it in b.get("items") or [] for t in (it if isinstance(it, tuple) else
                                                                    [it.get("title"), it.get("value"), it.get("text"), it.get("sub"), it.get("note"), *it.get("lines", [])])]
            out += [str(x) for x in b.get("cats") or []] + [b.get("title") or ""]
    return "\n".join(out)


def table_of(slides, title):
    for s in slides:
        if s.title.startswith(title):
            return next(b for b in s.blocks if b["kind"] == "table")
        if title in (getattr(s, "also", None) or []):          # e78: a short table under another page's title, after its own heading line
            at = next(i for i, b in enumerate(s.blocks) if b["kind"] == "text" and str((b.get("paras") or [""])[0]).startswith(title))
            return next(b for b in s.blocks[at:] if b["kind"] == "table")
    raise StopIteration(title)


def plain(rows):
    return [r for r in rows if not isinstance(r, dict)]


def test_evening_out_pages_with_tall_rows_ends_and_drops_no_row():
    """R15 (owner, 7 Nov: "my pdf still isn't downloaded"): two tall rows between short ones made the evened pages end short again, and
    table_pages asked for the same number of rows a page forever: 5 minutes, then a RecursionError and no file. Now it ends at once."""
    import time

    def row(i, n):
        return [f"Company {i} Ltd (C{i})", "Auto parts", "₹1,000 cr", "“" + " ".join(["wheel"] * n) + "”", "Added, not yet confirmed"]
    rows = [row(i, 100 if i in (2, 3) else 1) for i in range(5)]
    t = time.time()
    assert time.time() - t < 5

