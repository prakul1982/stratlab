"""The blog's own upkeep (the owner, 23 Dec: "blogs sort them out too, post whatever is needed, remove the rest, and I hope our loop of
posting new is still up"). Every theme people search leaves a hidden draft (intel/theme_routes.auto_post) that waited for someone to press
Publish; 69 were waiting. Once a day, from the newsletter job's clock (newsletter/job.research_posts; no job of its own):

- a draft that can never stand goes: no figures kept, fewer than two layers to compare, a headline for a name, or a theme the blog has a
  published post on already; of two drafts on one theme the one with more companies stays;
- on PUBLISH_DAYS one good draft goes up, dated that day: three layers or more, a dozen companies or more, figures under today's rules and
  every check a committed post passes (blog_research.theme_post_problems). One at a time, so the blog grows steadily and each post is read;
- a draft that isn't good enough within DRAFT_DAYS goes too (the theme's next read drafts it afresh);
- of weekly articles on near enough the same theme within a month, the newest stays on the site.

A post hidden in Admin stays hidden and is never removed (HIDDEN_KEY). Market briefs and the monthly research posts are never touched."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from . import blog, db
from .plans import IST

STATE_KEY = "blog:tidy"             # {"day", "at", "published", "removed", "hidden", "ready", "drafts"}
HIDDEN_KEY = "blog:hidden"          # the slugs a person hid in Admin
HOUR = 10                           # from 10 AM India time
PUBLISH_DAYS = (0, 3, 5)            # Monday, Thursday and Saturday (the weekly article goes up on Wednesday)
MIN_LAYERS = 3
MIN_COMPANIES = 12
DRAFT_DAYS = 30
WEEKLY_DAYS = 31


def hidden_by_hand() -> set[str]:
    v = db.json_value(db.get_setting(HIDDEN_KEY), [])
    return {str(x) for x in v} if isinstance(v, list) else set()


def note_hidden(slug: str, hidden: bool) -> None:
    """Admin hid (or showed) a post: remembered, so the upkeep never undoes it."""
    def change(raw):
        have = db.json_value(raw, [])
        have = [x for x in have if x != slug] if isinstance(have, list) else []
        return json.dumps((have + [slug] if hidden else have)[-500:])
    db.update_setting(HIDDEN_KEY, change)


def _companies(src: dict) -> int:
    return len({c.get("symbol") for r in src.get("rows") or [] for c in r.get("companies") or [] if c.get("symbol")})


def _layers(src: dict) -> int:
    from . import blog_research as BR
    from .intel import theme_data as td
    k = BR.theme_measure(src)
    return sum(1 for r in src.get("rows") or [] if r.get(k) is not None and (r.get(f"{k}_n") if r.get(f"{k}_n") is not None else r.get("n") or 0) >= td.MIN_BASE)


def good(src: dict) -> bool:
    """A draft worth a visitor's time: enough to compare, worked out under today's rules, and through every check of a committed post."""
    from . import blog_research as BR
    return (_layers(src) >= MIN_LAYERS and _companies(src) >= MIN_COMPANIES and not BR.stale_figures(src) and not BR.theme_post_problems(src))


def similar(a: str, b: str) -> bool:
    """Two themes' names near enough one theme ("Airlines", "Airline and travel"): every word of the shorter is in the longer."""
    from .intel.theme_library import normalise
    x, y = ({w for w in normalise(n).split() if w != "and"} for n in (a, b))
    return bool(x and y) and (x <= y or y <= x)


def plan(now: datetime) -> dict:
    """{"remove": {slug: why}, "ready": [slugs, the best first], "drafts": how many are left waiting}; nothing changed yet."""
    from . import blog_research as BR
    rows = [r for r in blog.admin_rows(2000) if r.get("kind") == "research" and str(r.get("slug") or "").startswith(BR.THEME_PREFIX)]
    srcs = blog.theme_sources(1000)
    kept = [srcs[r["slug"]] for r in rows if r.get("published") and r["slug"] in srcs]
    mine = hidden_by_hand() | set(db.json_value(db.get_setting(BR.SEED_KEY), {}) or {})      # (a committed post hidden since was hidden by hand)
    remove, ready, drafts = {}, [], 0
    todo = [r for r in rows if not r.get("published") and r["slug"] not in mine]
    todo.sort(key=lambda r: (-_companies(srcs.get(r["slug"]) or {}), str(r["slug"])))
    for r in todo:
        slug, src = r["slug"], srcs.get(r["slug"])
        why = ("no figures kept" if not src else BR.theme_problem(src)
               or ("the blog has this theme" if any(BR._theme_twin(src, o) for o in kept) else None))
        if not why:
            kept.append(src)
            if good(src):
                ready.append(slug)
                continue
            drafts += 1
            if str(r.get("published_at") or "")[:10] < (now - timedelta(days=DRAFT_DAYS)).date().isoformat():
                why = "not good enough in a month"
                drafts -= 1
        if why:
            remove[slug] = why
    return {"remove": remove, "ready": ready, "drafts": drafts}


def weekly_repeats(now: datetime) -> list[str]:
    """The weekly articles still on the site that a newer one on near enough the same theme came after within WEEKLY_DAYS."""
    from .weekly_article import PREFIX
    since = (now - timedelta(days=3 * WEEKLY_DAYS)).date().isoformat()
    rows = [r for r in blog.admin_rows(2000) if str(r.get("slug") or "").startswith(PREFIX) and r.get("published") and str(r["published_at"])[:10] >= since]
    rows.sort(key=lambda r: str(r["published_at"]), reverse=True)
    name = lambda r: weekly_theme(r["slug"])      # noqa: E731
    out = []
    for i, r in enumerate(rows):
        day = datetime.fromisoformat(str(r["published_at"]).replace("Z", "+00:00"))
        for newer in rows[:i]:
            gap = datetime.fromisoformat(str(newer["published_at"]).replace("Z", "+00:00")) - day
            if newer["slug"] not in out and newer.get("market") == r.get("market") and gap <= timedelta(days=WEEKLY_DAYS) and similar(name(r), name(newer)):
                out.append(r["slug"])
                break
    return out


def weekly_theme(slug: str) -> str:
    """The theme's words in a weekly article's address: "airlines" of weekly-airlines-in-2026-w52."""
    from .weekly_article import PREFIX
    return "-".join(slug[len(PREFIX):].split("-")[:-3]).replace("-", " ")


def weekly_now(slug: str) -> str | None:
    """The newest weekly article on the site on near enough the same theme and market as one that is no longer there (its theme renamed, or a
    repeat hidden: weekly_repeats), so its old address leads on to it; None for any other address."""
    m = re.fullmatch(r"weekly-(.+)-(in|us)-20\d\d-w\d\d", slug or "")
    if not m:
        return None
    tail = re.compile(rf"weekly-.+-{m.group(2)}-20\d\d-w\d\d")
    rows = [r for r in blog.admin_rows(2000) if r.get("published") and r["slug"] != slug and tail.fullmatch(str(r.get("slug") or ""))
            and similar(weekly_theme(slug), weekly_theme(r["slug"]))]
    return max(rows, key=lambda r: str(r["published_at"]))["slug"] if rows else None


def status() -> dict:
    v = db.json_value(db.get_setting(STATE_KEY), {})
    return v if isinstance(v, dict) else {}


def due(now: datetime) -> bool:
    local = now.astimezone(IST)
    return local.hour >= HOUR and status().get("day") != local.date().isoformat()


def run(now: datetime | None = None) -> dict:
    """The day's upkeep; the day is marked first (claimed), so two containers or a restart never publish twice."""
    now = now or datetime.now(timezone.utc)
    local, won = now.astimezone(IST), []
    day = local.date().isoformat()

    def claim(raw):
        won.clear()
        have = db.json_value(raw, {})
        if isinstance(have, dict) and have.get("day") == day:
            return None
        won.append(1)
        return json.dumps({**(have if isinstance(have, dict) else {}), "day": day})
    db.update_setting(STATE_KEY, claim)
    if not won:
        return status()
    p = plan(now)
    removed = [s for s in p["remove"] if blog.remove_draft(s)]
    hidden = [s for s in weekly_repeats(now) if blog.set_published(s, False, now)]
    up = None
    if local.weekday() in PUBLISH_DAYS and p["ready"]:
        up = p["ready"].pop(0)
        blog.publish_now(up, now)
    st = {"day": day, "at": now.isoformat(timespec="seconds"), "published": up, "removed": len(removed), "hidden": len(hidden), "ready": len(p["ready"]),
          "drafts": p["drafts"]}
    db.set_setting(STATE_KEY, json.dumps(st))
    print(f"blog upkeep: {st}")
    return st


def words(st: dict | None = None) -> str:
    st = status() if st is None else st
    if not st.get("at"):
        return "The daily tidy-up has not run yet: it runs from 10 AM IST."
    bits = [f"published {st['published']}" if st.get("published") else "",
            f"removed {st['removed']} draft{'s' if st['removed'] != 1 else ''} that could never go up" if st.get("removed") else "",
            f"hid {st['hidden']} repeated weekly article{'s' if st['hidden'] != 1 else ''}" if st.get("hidden") else ""]
    did = ", ".join(b for b in bits if b) or "nothing to do"
    return (f"Last tidy-up: {did}. {st.get('ready') or 0} good draft{'s' if st.get('ready') != 1 else ''} waiting: one goes up each Monday, Thursday and "
            "Saturday. A theme article goes up every Wednesday, and a market brief every trading day.")
