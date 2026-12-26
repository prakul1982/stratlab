"""The weekly theme article (auto105, owner 2 Dec: "once a week, an automatic public blog post from one theme's stored facts"): a short post on
the public blog, written from one theme's kept figures (the theme posts' sources: blog_research.theme_source, stored with each theme post,
or the committed blog_themes/*.json), never from a number typed by hand and never by AI.

- What it says: a title led by the theme's largest three-year margin move (or, without one, the gap between its layers' medians), the
  theme's counts with the day the figures were worked out and the year they are of, each layer's move, each layer's median as a chart, a
  link to the theme's public page and one to test an idea free (/new), and the method. Facts and arithmetic only; blog_research's own
  checks keep it off the site when a word reads as advice, a data provider is named or a number isn't in its figures.
- Which theme: each week the theme whose article is oldest (never written first), in a fixed order, so every theme comes round.
- When: once per India week, from Wednesday 9:00 IST, from the newsletter job's clock (newsletter/job.research_posts; no job of its own).
  The week is claimed in the database first (compare-and-set), so two containers or a restart never post twice.
- Search: kept out of search (indexable false: noindex, not in the blog's lists, sitemap or feed) until the owner approves the format and
  turns on Admin → Emails and posts → Growth and sign-up emails → "Weekly articles in search" (growth flag weekly_index), which also lists the ones already made.

Kept in app_settings: weekly:article -> {"week": "2026-W49", "done": {theme key: week}, "last": {slug, theme, at}}."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from . import blog, db
from .plans import IST

PREFIX = "weekly-"
STATE = "weekly:article"
RUN_DAY = 2                       # Wednesday (Monday is 0)
RUN_HOUR = 9                      # India time
REPEAT_WEEKS = 8                  # a theme near enough one written about this recently waits its turn
FREE_TRY = "/new"                 # the guest try for a visitor (Gate shows it), the idea builder once signed in


def week_of(now: datetime) -> str:
    y, w, _ = now.astimezone(IST).isocalendar()
    return f"{y}-W{w:02d}"


def due(now: datetime) -> bool:
    local = now.astimezone(IST)
    return local.weekday() > RUN_DAY or (local.weekday() == RUN_DAY and local.hour >= RUN_HOUR)


def _name(src: dict) -> str:
    return str(src.get("theme") or src.get("sector") or "")


def _key(src: dict) -> str:
    from .intel import theme_data as td
    return f"{td.slug(src.get('theme') or src.get('sector') or 'theme')}-{(src.get('region') or 'IN').lower()}"


def sources() -> list[dict]:
    """Every theme's kept figures: the stored theme post's where it has them (the latest read), else the committed one."""
    from . import blog_research
    out: dict[str, dict] = {}
    for src in blog_research.committed_theme_sources():
        out[_key(src)] = src
    try:
        for src in blog.theme_sources().values():
            k = _key(src)
            if (src.get("v") or 1) >= 2 and str(src.get("read_on") or "") >= str((out.get(k) or {}).get("read_on") or ""):
                out[k] = src
    except Exception as e:                       # the committed figures still serve
        print("weekly article: stored theme figures not read:", str(e)[:120])
    return [out[k] for k in sorted(out)]


def title_name(src: dict) -> str:
    """The theme's name for a title, with its market: "Telecom (India)", "Semiconductors (US)"; a long description in brackets is left out
    ("Utilities (Indian power, gas and …)" is "Utilities (India)")."""
    import re
    sector = str(src.get("sector") or src.get("theme") or "Theme")
    base = re.sub(r"\s*\([^()]*\)\s*$", "", sector).strip() or sector
    market = {"IN": "India", "US": "US"}.get(src.get("region") or "IN", "")
    return base if not market or re.search(r"\b(India|Indian|US|American)\b", base) else f"{base} ({market})"


def _hook(src: dict, shown: list[dict], f, what: str) -> tuple[str, dict | None]:
    """The title's figure: the largest three-year move of a layer's combined margin, else the gap between the highest and lowest medians."""
    from .intel import theme_data as td
    name = title_name(src)
    names = {r["layer"] for r in src.get("rows") or []}
    moves = [n for n in src.get("notable") or [] if n.get("kind") == "move" and n.get("layer") in names and isinstance(n.get("move"), (int, float))]
    if moves:
        top = max(moves, key=lambda n: abs(n["move"]))
        return (f"{name}: {top['layer']}, combined EBITDA margin from {td.pts(top['from'])} to {td.pts(top['to'])} "
                f"({top['from_year']} to {top['to_year']})"), top
    if len(shown) >= 2:
        hi = max(shown, key=lambda r: r["_v"])
        lo = min(shown, key=lambda r: r["_v"])
        return f"{name}: median {what} from {f(lo['_v'])} ({lo['layer']}) to {f(hi['_v'])} ({hi['layer']})", None
    return f"{name}: the theme in figures", None


def article(src: dict, now: datetime | None = None, indexable: bool = False) -> dict:
    """The week's post from one theme's figures. Its own words only; the numbers are the figures' (blog_research.figures_not_in_source)."""
    from . import blog_research as br
    from .intel import theme_data as td
    now = now or datetime.now(timezone.utc)
    region = src.get("region") or "IN"
    sector = src.get("sector") or src.get("theme") or "Theme"
    rows = [r for r in src.get("rows") or [] if r.get("n")]
    key = br.theme_measure(src)
    what = "return on equity" if key == "roe" else "EBITDA margin"
    fmt = lambda v: br.half_up_pc(v, bool(src.get("whole")))       # noqa: E731
    shown = [{**r, "_v": r[key]} for r in rows if r.get(key) is not None and (r.get(f"{key}_n") or 0) >= td.MIN_BASE]
    title, top = _hook(src, shown, fmt, what)
    total = src.get("total") or src.get("members") or 0
    where = {"IN": "Indian", "US": "US"}.get(region, "")
    per = src.get("period") or {}
    day = br._day(src.get("read_on")) if src.get("read_on") else ""
    intro = (f"{total:,} listed {where + ' ' if where else ''}compan{'y is' if total == 1 else 'ies are'} in StratLab's map of this theme, "
             f"sorted into {len(rows)} layer{'' if len(rows) == 1 else 's'} of its value chain by what each company's own description says it does.")
    if per.get("year"):
        intro += f" Every figure is from the companies' latest full-year accounts, the year to {per['year']}."
    if day:
        intro += f" Worked out on {day}; the figures change when the theme is read again."
    moves = [n for n in src.get("notable") or [] if n.get("kind") == "move" and n.get("layer") in {r["layer"] for r in rows}]
    tiles = [{"v": f"{total:,}", "l": "companies", "s": "in the theme"}, {"v": str(len(rows)), "l": "layers", "s": "of its value chain"}]
    if top:
        tiles.append({"v": f"{'+' if top['move'] > 0 else '−'}{td.f1(abs(top['move']))} pts", "l": "largest margin move",
                      "s": f"{top['layer']}, {top['from_year']} to {top['to_year']}"})
    blocks: list[dict] = [{"t": "p", "text": intro}, {"t": "stats", "items": tiles}]
    if moves:
        blocks += [{"t": "h2", "text": "How each layer's margin moved over three years"},
                   {"t": "ul", "items": [f"{n['layer']}: combined EBITDA margin of its {n['n']} companies {'up' if n['move'] > 0 else 'down'} "
                                         f"{td.f1(abs(n['move']))} points, from {td.pts(n['from'])} in {n['from_year']} to {td.pts(n['to'])} in {n['to_year']}."
                                         for n in moves]},
                   {"t": "note", "text": "A layer's combined margin adds the same companies' figures together in each year (their operating profit over "
                                         "their revenue), so it can differ from the layer's median below."}]
    if len(shown) >= 2:
        blocks += [{"t": "h2", "text": f"Median {what} by layer"},
                   {"t": "hbar", "caption": f"Median {what} of each layer's companies, latest full year",
                    "rows": [{"label": r["layer"], "value": r["_v"], "text": fmt(r["_v"])} for r in shown],
                    "note": f"A layer is drawn on a median of {td.MIN_BASE} companies or more."}]
    page = src.get("page") or br.theme_page_path(src.get("theme") or sector, region)
    blocks += [{"t": "h2", "text": "See it for yourself"},
               {"t": "p", "text": ["Every company in each layer, with what its place rests on, is on the ", {"a": f"{sector} theme page", "href": page},
                                   " (no sign-in). Have a trading idea about one of these companies? ",
                                   {"a": "Test it free, no sign-in to try", "href": FREE_TRY},
                                   ": five years of real prices, after costs, with four checks for luck."]},
               {"t": "details", "title": "How these figures were worked out", "items": [x for x in [
                   src.get("basis") or "",
                   "A layer's median is its middle company's figure, so one very large or very small company doesn't set it.",
                   "Facts and arithmetic only: nothing here says what to do with a share."] if x]}]
    week = week_of(now).lower()
    summary = (f"{title}. " if top else "") + intro
    if len(summary) > 380:                       # cut on a sentence, never inside a figure ("2026" cut to "202")
        cut = summary[:380].rsplit(". ", 1)[0]
        summary = cut + "."
    return {"slug": f"{PREFIX}{_key(src)}-{week}", "kind": "research", "market": region if region in ("IN", "US") else None,
            "title": title, "summary": summary[:380], "blocks": blocks, "published_at": blog.now_iso(now), "indexable": bool(indexable),
            "published": True, "day": blog.now_iso(now)[:10], "src": src}


def problems(src: dict, post: dict) -> list[str]:
    from . import blog_research
    return blog_research.theme_post_problems(src, post)


def pick(state: dict, srcs: list[dict], now: datetime) -> tuple[dict, dict] | None:
    """(the theme's figures, its post) for this week: the theme whose article is oldest, never written first; one whose post fails its checks
    is passed over."""
    done = state.get("done") or {}
    # R210 (live, December: three weeks running on airlines, "Airline and travel", "Airlines and travel" and "Airlines", each its own key): a
    # theme near enough one of the last REPEAT_WEEKS' waits behind every other
    from .blog_tidy import similar
    since = week_of(now - timedelta(weeks=REPEAT_WEEKS))
    recent = [s for s in srcs if (done.get(_key(s)) or "") > since]
    again = lambda s: any((r.get("region") or "IN") == (s.get("region") or "IN") and similar(_name(r), _name(s)) for r in recent)      # noqa: E731
    for src in sorted(srcs, key=lambda s: (again(s), done.get(_key(s)) or "", _key(s))):
        post = article(src, now)
        if not problems(src, post):
            return src, post
    return None


def run_if_due(now: datetime | None = None) -> dict | None:
    """This week's article, once (the week claimed first). Returns what was made, or None when nothing was due or nothing could be."""
    from . import growth
    now = now or datetime.now(timezone.utc)
    if not due(now):
        return None
    week = week_of(now)
    state = db.json_value(db.get_setting(STATE), {})
    if state.get("week") == week:
        return None
    won = []

    def claim(raw):
        won.clear()
        have = db.json_value(raw, {})
        if have.get("week") == week:
            return None
        won.append(1)
        return json.dumps({**have, "week": week})
    db.update_setting(STATE, claim)
    if not won:
        return None
    got = pick(state, sources(), now)
    if not got:
        print("weekly article: no theme's figures passed the checks this week")
        return None
    src, post = got
    post["indexable"] = growth.on("weekly_index")
    result = blog.upsert_research(post, now)
    k = _key(src)
    db.update_setting(STATE, lambda raw: json.dumps({**db.json_value(raw, {}), "week": week,
                                                     "done": {**(db.json_value(raw, {}).get("done") or {}), k: week},
                                                     "last": {"slug": post["slug"], "theme": k, "at": now.isoformat(timespec="seconds")}}))
    return {"slug": post["slug"], "result": result, "indexable": post["indexable"]}


def apply_index(on: bool) -> int:
    """The owner's switch: every weekly article in search (on) or kept out of it (off). Returns how many posts it changed."""
    rows = blog._t().select("slug,indexable").like("slug", f"{PREFIX}%").limit(500).execute().data or []
    change = [r["slug"] for r in rows if bool(r.get("indexable")) != bool(on)]
    for slug in change:
        blog._t().update({"indexable": bool(on), "updated_at": blog.now_iso()}).eq("slug", slug).execute()
    return len(change)


def admin_rows(limit: int = 12) -> list[dict]:
    try:
        rows = (blog._t().select("slug,title,published_at,indexable,published").like("slug", f"{PREFIX}%")
                .order("published_at", desc=True).limit(limit).execute().data or [])
    except Exception:
        return []
    return [{"slug": r["slug"], "title": r.get("title"), "at": str(r.get("published_at") or "")[:10], "indexable": bool(r.get("indexable")),
             "published": bool(r.get("published")), "url": f"/blog/{r['slug']}"} for r in rows]
