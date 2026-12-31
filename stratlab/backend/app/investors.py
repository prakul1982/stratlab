"""Public pages of named individual holders (feat108): /investors/in, the individuals who hold above 1% in the most listed companies,
and /investors/in/<slug>, one person's every company above 1% in the latest shareholding filing, with the change since the quarter before.

The data is the named-holders store (shareholders.py): each company's quarterly shareholding pattern names every public holder above 1%.
Nobody is picked by hand. The list is a rule over that store:
- a holder is an individual: a public holder the filing files as an individual (resident, non-resident or foreign), not a company, fund,
  trust, HUF, director or promoter's relative (INDIVIDUAL_KINDS);
- one person's spellings are put together by a rule (merge_names): the same first and last word, and the shorter spelling's middle words a
  subsequence of the longer's, an initial matching the word it starts ("ASHISH R KACHOLIA" and "ASHISH RAMESHCHANDRA KACHOLIA"); a short
  spelling that fits two different long ones is left on its own rather than guessed;
- the list is the TOP people by the number of companies whose latest filing names them above 1%, at least MIN_COMPANIES each, ties
  alphabetical.

Facts only, in neutral words: "holds above 1% in the latest shareholding filing". Nobody is ranked as good, called a "superstar", or said to
be worth copying; no returns are worked out and nothing says buy or sell. The pages read stored data only (no source call, no AI); what they
show is worked out at most once every FOR seconds and kept small (bounded caches)."""
import html
import re
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from . import shareholders, stock_pages
from .auth import current_profile
from .config import settings
from .responses import err, ok
from .share import FACTS_LINE, day_text
from .titles import page_title

router = APIRouter(include_in_schema=False)
api_router = APIRouter(tags=["invest"])

INDIVIDUAL_KINDS = {"Individual", "Non-resident Indian", "Foreign individual"}
TOP = 50                       # people on the index page
MIN_COMPANIES = 2              # companies above 1% a person needs to be on it
FOR = 600                      # seconds the list and each page's rows are kept before they are worked out again
STALE = 6 * 3600               # seo182: a list older than FOR (and younger than this) answers while one thread works it out again behind it
MAX_PAGES = 64                 # investor pages' rows kept in memory at once
CACHE = "public, max-age=600, s-maxage=21600, stale-while-revalidate=86400"
MISSING_CACHE = "public, max-age=60, s-maxage=300"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\Z")
HOLDS = "holds above 1% in the latest shareholding filing"
METHOD = ("How this page is made: every listed company files its shareholding pattern with the exchange each quarter, naming every public "
          "holder above 1%. This page lists the companies whose latest filing names this person above 1%, with the stake as filed and the "
          "change since the company's filing for the quarter before. A line marked “no longer above 1%” means the latest filing "
          "doesn't name the person: the stake may have been sold or may simply be under 1%. Spellings of one name are put together by a "
          "rule (the same first and last name, the middle names or initials agreeing). Names are as filed; StratLab works out no figure "
          "here and nothing on this page is a recommendation.")
INDEX_METHOD = ("Who is listed: individuals (not companies, funds or trusts, and not a company's directors or promoters' relatives) named "
                "above 1% in the latest shareholding filing of at least " + str(MIN_COMPANIES) + " listed companies, the " + str(TOP) +
                " named in the most companies, ties in alphabetical order. The list follows the filings: it is worked out again as new "
                "filings come in, never picked by hand.")

SORT_JS = (Path(__file__).with_name("investors_sort.js")).read_text(encoding="utf-8")
import hashlib  # noqa: E402
SORT_JS_V = hashlib.sha1(SORT_JS.encode()).hexdigest()[:8]

_lock = threading.Lock()
_memo: dict = {}               # "list" -> (at, [...]); "slices" -> {slug: (keys, companies)}; ("page", slug) -> (at, {...})


def forget():
    """Drop what is kept in memory (between tests)."""
    with _lock:
        _memo.clear()


# ---------- names ----------
def _initial_fits(a: str, b: str) -> bool:
    """One middle word fits another: the same word, or one is a single letter that starts the other."""
    return a == b or (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b))


def tail_of(short: list[str], long: list[str]) -> bool:
    """acc123 (LIVE21 N-08: "Mahendra Girdharilal" and "Mahendra Girdharilal Wadhwani", both holding Cyber Media): the shorter name is the longer one
    without its surname tail: the same first word, every other word of the shorter the next words of the longer, in order, and the
    longer's extra words only at the end."""
    return len(short) >= 2 and len(long) > len(short) and short == long[:len(short)]


def compatible(short: list[str], long: list[str]) -> bool:
    """Whether two names (word lists, `short` no longer than `long`) can be one person: the same first and last word, and every middle
    word of the shorter fits a middle word of the longer, in order."""
    if len(short) < 2 or len(long) < 2 or short[0] != long[0] or short[-1] != long[-1]:
        return False
    rest = iter(long[1:-1])
    return all(any(_initial_fits(w, x) for x in rest) for w in short[1:-1])


def merge_names(keys: list[str], companies: dict | None = None) -> list[list[str]]:
    """Name keys (shareholders.norm) put together as people: each key joins the one group whose longest spelling it is compatible with,
    longest keys first; a key that fits none starts a group, and one that fits two groups (two different people it could be) stays alone.
    `companies` ({key: {symbols}}, acc123): a name that is another's without its surname tail (tail_of) also joins it when both are named in a
    company alike (a unique longer name sharing the first words and a holding)."""
    groups: list[list[list[str]]] = []
    by_ends: dict[tuple[str, str], list[int]] = {}
    by_first: dict[str, list[int]] = {}
    for key in sorted(set(keys), key=lambda k: (-len(k.split()), -len(k), k)):
        words = key.split()
        if len(words) < 2:
            groups.append([words])
            continue
        fits = [i for i in by_ends.get((words[0], words[-1]), []) if compatible(words, groups[i][0])]
        if companies and not fits:
            mine = companies.get(key) or set()
            fits = [i for i in by_first.get(words[0], []) for g in [groups[i]] if tail_of(words, g[0]) and mine & set().union(*(companies.get(" ".join(w)) or set() for w in g))]
        if companies and not fits and len(words) >= 2 and len(words[1]) > 2 and words[1] not in GENERIC_SECOND:
            # acc126 (LIVE22 C21-1/A N-08: "Mahendra Girdharilal" 11 and "Mahendra Girdharilal Wadhwani" 13, no company in common): a name
            # that is the front of exactly one longer name, and not a common pair of words, is that person
            fits = [i for i in by_first.get(words[0], []) if tail_of(words, groups[i][0])]
        if len(fits) == 1:
            groups[fits[0]].append(words)
            continue
        groups.append([words])
        by_ends.setdefault((words[0], words[-1]), []).append(len(groups) - 1)
        by_first.setdefault(words[0], []).append(len(groups) - 1)
    return [[" ".join(w) for w in g] for g in groups]


# acc126 (LIVE22 C21-1: "Nksquared" listed under Individuals): a row a filing files as an individual whose name is one word, or carries a
# firm's word, is a firm and not a person.
FIRM_WORDS = {"capital", "capitals", "advisors", "advisers", "advisory", "investment", "investments", "investors", "ventures", "venture",
              "holdings", "holding", "partners", "partner", "squared", "fund", "funds", "trust", "llp", "llc", "pvt", "ltd", "limited", "inc",
              "corp", "corporation", "company", "co", "securities", "finance", "financial", "enterprises", "enterprise", "family", "office",
              "opportunities", "associates", "management", "wealth", "asset", "assets", "equity", "equities", "group", "services", "bank",
              "insurance", "fintech", "technologies", "industries", "trading", "traders", "consultants", "consultancy", "properties", "realty"}


def looks_like_firm(name: str) -> bool:
    words = re.sub(r"[^a-z0-9 ]+", " ", str(name or "").lower()).split()
    return len(words) < 2 or any(w in FIRM_WORDS for w in words) or bool(re.search(r"(?:squared?|sq)$", words[0] if words else ""))


# a middle word that many different people share: a name of two words ending in one is not enough to say two spellings are one person
GENERIC_SECOND = {"kumar", "kumari", "singh", "devi", "lal", "chand", "chandra", "prasad", "ram", "rani", "bai", "mohan", "dev", "raj"}


def _proper(name: str) -> str:
    """A name as filed, in its own case, or title case when filed all in capitals or lower case ("ASHISH KACHOLIA" -> "Ashish Kacholia")."""
    words = shareholders.tidy_name(name).strip(" .,;").split()
    while len(words) > 2 and re.sub(r"[^A-Z]", "", words[0].upper()) in shareholders.HONORIFICS:
        words = words[1:]                 # "Mr. Vijay Kedia" -> "Vijay Kedia"
    n = " ".join(words)
    if n.isupper() or n.islower():
        n = " ".join(w[:1].upper() + w[1:].lower() for w in n.split())
    return n


def slug_of(words: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-")[:80]


# ---------- the list ----------
def _individuals() -> dict[str, dict]:
    """Every individual's name key in each company's latest stored quarter: {key: {"companies": {symbol}, "spelt": {name: n}, "filed"}}."""
    out: dict[str, dict] = {}
    for sym, co in shareholders._index().items():
        qs = sorted(co["q"])
        if not qs:
            continue
        latest = co["q"][qs[-1]] or {}
        filed = str(latest.get("filed") or qs[-1])[:10]
        for r in shareholders._rows(latest):
            if r["group"] != "public" or r["kind"] not in INDIVIDUAL_KINDS or not r["key"] or looks_like_firm(r["name"]):
                continue
            k = out.setdefault(r["key"], {"companies": set(), "spelt": {}, "filed": ""})
            k["companies"].add(sym)
            k["spelt"][r["name"]] = k["spelt"].get(r["name"], 0) + 1
            k["filed"] = max(k["filed"], filed)
    return out


_working = threading.Lock()     # seo172: one working out of the list at a time; whoever asks meanwhile waits for it and takes its result


def _where(index: dict, keys: set[str]) -> dict[str, set[str]]:
    """{name key: the companies whose two latest stored quarters name it}, for the keys asked only (one pass over the index)."""
    out: dict[str, set[str]] = {}
    for sym, co in index.items():
        for q in sorted(co["q"])[-2:]:
            for r in shareholders._rows(co["q"][q]):
                if r["key"] in keys:
                    out.setdefault(r["key"], set()).add(sym)
    return out


def people() -> list[dict]:
    """The index page's list: [{"slug", "name", "keys", "companies", "filed"}], the TOP individuals named above 1% in the most companies'
    latest filings (MIN_COMPANIES or more), most first, then by name. Worked out at most once every FOR seconds; seo182: a list older than
    that (up to STALE) answers at once while one thread works it out again behind it (working it out reads the whole holders' index, about
    19 s live, and every person page and the sitemap wait on the list)."""
    now = time.time()
    with _lock:
        hit = _memo.get("list")
        if hit and now - hit[0] < FOR:
            return hit[1]
    if hit and now - hit[0] < STALE:
        _work_out_behind()
        return hit[1]
    with _working:
        with _lock:
            hit = _memo.get("list")
            if hit and time.time() - hit[0] < FOR:
                return hit[1]
        return _work_out()


def _work_out_behind() -> None:
    """Work the list out again in a thread of its own, once at a time (none when a working out is already under way)."""
    if not _working.acquire(blocking=False):
        return

    def work():
        try:
            _work_out()
        except Exception as e:          # the list held answers until the next try
            print("investors list:", str(e)[:120])
        finally:
            _working.release()
    threading.Thread(target=work, daemon=True, name="investors-list").start()


def _work_out() -> list[dict]:
    # seo172 (/sitemaps/investors.xml gave no answer in 60 s, 16 Dec): the holders' index (20.8 MB live) is larger than its cache keeps, so
    # each read of it reads every stored company again (about 19 s), and this list read it once and then again for each of its 100 people.
    # Now it is read once, and each person's holdings are looked up only in the companies that name them (_where): the same rows.
    index = shareholders._index()
    with shareholders.pinned(index):
        ind = _individuals()
    rows = []
    for keys in merge_names(list(ind), {k: v["companies"] for k, v in ind.items()}):
        cos = set().union(*(ind[k]["companies"] for k in keys))
        if len(cos) < MIN_COMPANIES:
            continue
        spelt: dict[str, int] = {}
        for k in keys:
            for n, c in ind[k]["spelt"].items():
                spelt[n] = spelt.get(n, 0) + c
        name = _proper(min(spelt.items(), key=lambda kv: (-kv[1], kv[0]))[0])
        longest = max(keys, key=lambda k: (len(k.split()), len(k)))
        rows.append({"name": name, "keys": sorted(keys), "companies": len(cos), "filed": max(ind[k]["filed"] for k in keys),
                     "_short": slug_of(" ".join([longest.split()[0], longest.split()[-1]])), "_long": slug_of(longest)})
    rows.sort(key=lambda r: (-r["companies"], r["name"].lower()))
    # acc123 (LIVE21 N-08: Rekha Jhunjhunwala 22 on the index, 24 on her page): the count is the page's own, the companies where the person's
    # spellings hold a stake (shareholders.holdings: any group of holder, not only the public individuals the first pass reads)
    where = _where(index, {shareholders.norm(k) for r in rows[:TOP * 2] for k in r["keys"]})
    for r in rows[:TOP * 2]:
        mine = set().union(*(where.get(shareholders.norm(k)) or set() for k in r["keys"]))
        with shareholders.pinned({s: index[s] for s in mine}):
            h = shareholders.holdings(r["keys"])
        r["companies"] = max(r["companies"], h["count"])
        r["_cos"] = frozenset(mine)
        # conv133 (LIVE23C-004): what changed this quarter, for the "Well-known investors" strip (the same counts as the person page's summary)
        r["moves"] = {c: sum(1 for x in h["rows"] if x.get("change") == c) for c in ("new", "up", "down", "dropped")}
    rows.sort(key=lambda r: (-r["companies"], r["name"].lower()))
    rows = rows[:TOP]
    shorts: dict[str, int] = {}
    for r in rows:
        shorts[r["_short"]] = shorts.get(r["_short"], 0) + 1
    seen: set[str] = set()
    for r in rows:                    # "ashish-kacholia"; two people of the same first and last name keep their middle names
        s = r["_short"] if shorts[r["_short"]] == 1 else r["_long"]
        base, n = s, 2
        while s in seen:
            s, n = f"{base}-{n}", n + 1
        seen.add(s)
        r["slug"] = s
        del r["_short"], r["_long"]
    # seo182: each person's companies (the ones whose two latest quarters name a spelling of theirs, as holdings() finds them), so their page
    # reads those few companies, not the whole index again (about 19 s live); a few thousand symbols at most, kept with the list it came from
    slices = {r["slug"]: (tuple(r["keys"]), r.pop("_cos")) for r in rows if "_cos" in r}
    for r in rows:
        r.pop("_cos", None)
    with _lock:
        _memo["list"] = (time.time(), rows)
        _memo["slices"] = slices
    return rows


def find(slug: str) -> dict | None:
    return next((p for p in people() if p["slug"] == slug), None)


def holdings_of(person: dict) -> dict:
    """One person's lines (shareholders.holdings over their spellings), kept FOR seconds, at most MAX_PAGES people at a time."""
    now, key = time.time(), ("page", person["slug"], tuple(person["keys"]))
    with _lock:
        hit = _memo.get(key)
        if hit and now - hit[0] < FOR:
            return hit[1]
    got = _holdings(person)
    rows = [r for r in got["rows"] if r.get("pct") is not None or r.get("change") == "dropped"]
    for r in rows:
        r["status"] = {"new": "New above 1%", "up": "Up", "down": "Down", "same": "Same", "dropped": "No longer above 1%"}.get(r.get("change"), "")
    for r in rows:                    # the company's name as its own page names it ("XPRO INDIA LIMITED" filed in capitals: "Xpro India Ltd")
        r["company"] = _company_name(r["symbol"], r["company"])
    rows.sort(key=lambda r: (r.get("pct") is None, -(r.get("pct") or 0), r["company"].upper()))
    out = {"rows": rows, "held": sum(1 for r in rows if r.get("pct") is not None), "new": sum(1 for r in rows if r.get("change") == "new"),
           "exited": sum(1 for r in rows if r.get("change") == "dropped"),
           # ux128 (C21-2): the rows behind the page's top summary, by what changed against the quarter before
           "changes": {k: [r for r in rows if r.get("change") == c] for k, c in (("new", "new"), ("raised", "up"), ("cut", "down"), ("exited", "dropped"))},
           "filed": max((str(r.get("filed") or r.get("quarter") or "")[:10] for r in rows), default="") or None}
    with _lock:
        if len(_memo) > MAX_PAGES:
            for k in [k for k in _memo if k not in ("list", "slices")][:len(_memo) // 2]:
                _memo.pop(k, None)
        _memo[key] = (time.time(), out)
    return out


def _holdings(person: dict) -> dict:
    """shareholders.holdings over the person's spellings, read from their own companies when the list has them (seo182), else from the whole
    index (a person the list doesn't hold, or a read of one of their companies failed)."""
    with _lock:
        got = (_memo.get("slices") or {}).get(person.get("slug"))
    if got and got[0] == tuple(person["keys"]):
        try:
            with shareholders.pinned(shareholders.index_of(got[1])):
                return shareholders.holdings(person["keys"])
        except Exception as e:
            print("investor page slice:", str(e)[:120])
    return shareholders.holdings(person["keys"])


def _company_name(symbol: str, filed: str) -> str:
    try:
        listed = (stock_pages.companies("IN").get(symbol) or {}).get("name")
    except Exception:
        listed = None
    return str(listed or stock_pages.tidy_in_name(filed) or filed or symbol)


# ---------- the sitemap ----------
def path(slug: str | None = None) -> str:
    return "/investors/in" + (f"/{slug}" if slug else "")


def sitemap_rows(site: str) -> list[tuple[str, str | None]]:
    """(address, day) for the sitemap: the index page (the newest filing among the people listed) and each person's page (the newest
    filing that names them)."""
    rows = people()
    newest = max((r["filed"] for r in rows if r.get("filed")), default=None)
    return [(site + path(), newest)] + [(site + path(r["slug"]), r.get("filed") or None) for r in rows]


def latest_day() -> str:
    return max((r["filed"] for r in people() if r.get("filed")), default="")


# ---------- pages ----------
STYLE = ("<style>.sortable th button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:4px;min-height:44px;font-weight:600}"
         ".sortable th button:focus-visible{outline:2px solid var(--blue);outline-offset:2px}.sortable th[aria-sort=ascending] button::after{content:\"▲\";font-size:11px}"
         ".sortable th[aria-sort=descending] button::after{content:\"▼\";font-size:11px}.cotbl.inv{max-height:80vh;overflow:auto}"
         ".cotbl.inv thead th{position:sticky;top:0;background:var(--card);z-index:1}.cotbl.inv td{white-space:nowrap}"
         ".cotbl.inv td:first-child{white-space:normal;min-width:180px}.chg-up{color:var(--up)}.chg-down{color:var(--down)}"
         ".wk{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px}"
         ".wk li{display:flex;flex-direction:column;gap:2px;padding:12px 16px;border:1px solid var(--tile-line);border-radius:14px;background:var(--tile)}"
         "@media (max-width:640px){.cotbl.inv table{font-size:14px}}</style>")


def _script() -> str:
    return f'<script src="/investors/sort.js?v={SORT_JS_V}" defer></script>'


def _th(label: str, kind: str = "num", left: bool = False, first: str | None = None) -> str:
    cls = ' class="l"' if left else ""
    sort = f' aria-sort="{first}"' if first else ""
    return f'<th scope="col"{cls} data-kind="{kind}"{sort}><button type="button">{html.escape(label)}</button></th>'


def _pct(v) -> str:
    return "–" if v is None else f"{v:.2f}%"


def _change_cell(r: dict) -> str:
    d = r.get("pct_change")
    if d is None:
        return '<td data-v="">–</td>'
    if abs(d) < 0.005:
        return '<td data-v="0">0.00 pts</td>'
    up = d > 0
    # ▲/▼ in green and red (house rule), the points of the company's shares as filed
    return f'<td data-v="{d}" class="{"chg-up" if up else "chg-down"}">{"▲" if up else "▼"} {abs(d):.2f} pts</td>'


def _summary(got: dict) -> str:
    """ux128 (C21-2): what changed this quarter in four lines (new, raised, cut, no longer above 1%), each with its companies linked and the
    points of the change; a line with nobody is left out, and none at all when nothing changed (or there is no earlier quarter to compare)."""
    e = html.escape
    ch = got.get("changes") or {}
    lines = ""
    for key, label in (("new", "New above 1%"), ("raised", "Raised"), ("cut", "Cut"), ("exited", "No longer above 1%")):
        rs = ch.get(key) or []
        if not rs:
            continue
        def one(r):
            d = r.get("pct_change")
            tail = "" if d is None or key in ("new", "exited") else f' <span class="{"chg-up" if d > 0 else "chg-down"}">{"▲" if d > 0 else "▼"} {abs(d):.2f} pts</span>'
            return f'<a href="{e(stock_pages.path("IN", r["symbol"]))}">{e(r["company"])}</a>{tail}'
        lines += f'<li><strong>{label} ({len(rs)}):</strong> {", ".join(one(r) for r in rs)}</li>'
    if not lines:
        return ""
    return (f'<section class="card" data-quarter-changes><h2>What changed this quarter</h2><ul>{lines}</ul>'
            '<p class="muted small">Against each company\'s filing for the quarter before. StratLab keeps one earlier quarter per company, so there is no longer history here.</p></section>')


WELL_KNOWN = 8                 # people in the "Well-known investors" strip: the first WELL_KNOWN of the list, named in the most companies


def _strip(rows: list[dict]) -> str:
    """conv133 (LIVE23C-004): the "Well-known investors" strip over the table. A rule, not a hand-typed list: the WELL_KNOWN people named above 1% in the
    most companies' latest filings, each with the count of companies and what changed this quarter against the quarter before."""
    e = html.escape
    cards = ""
    for r in rows[:WELL_KNOWN]:
        m = r.get("moves") or {}
        bits = [f"{m[k]} {w}" for k, w in (("new", "new"), ("up", "raised"), ("down", "cut"), ("dropped", "no longer above 1%")) if m.get(k)]
        cards += (f'<li><a href="{e(path(r["slug"]))}"><strong>{e(r["name"])}</strong></a> '
                  f'<span class="muted small">{r["companies"]} companies · {e(", ".join(bits) if bits else "no change this quarter")}</span></li>')
    return ('<section class="card" data-well-known><h2>Well-known investors</h2>'
            f'<p class="muted small">The {min(WELL_KNOWN, len(rows))} named above 1% in the most companies\' latest filings, with what changed this quarter. Picked by that rule from the filings, not by hand.</p>'
            f'<ul class="wk">{cards}</ul></section>')


def render(person: dict, got: dict) -> str:
    e = html.escape
    site = settings.PUBLIC_SITE_URL
    canonical = site + path(person["slug"])
    name = person["name"]
    held = got["held"]
    title = page_title(f"{name}: companies held above 1%")
    desc = (f"{name} {HOLDS} of {held} listed compan{'y' if held == 1 else 'ies'} in India, with each stake and the change since the quarter "
            "before. Facts from filings, not advice.")
    crumbs_html, crumbs_ld = stock_pages._crumbs([("Investors", path()), (name, path(person["slug"]))])
    ld = stock_pages._ld({"@context": "https://schema.org", "@type": "Dataset", "name": f"{name}: companies held above 1% (India)",
                          "description": stock_pages.clamp_desc(desc, 300), "url": canonical, "dateModified": got.get("filed") or person.get("filed"),
                          "creator": {"@type": "Organization", "name": "StratLab", "url": site}, "isAccessibleForFree": True,
                          "about": {"@type": "Person", "name": name}}) + crumbs_ld
    head = stock_pages._head(title, desc, canonical, extra=ld + STYLE)
    app = f"{site}/invest/holders?investor={person['slug']}"
    rows = ""
    for r in got["rows"]:
        filed = str(r.get("filed") or "")[:10]
        rows += (f'<tr><td data-v="{e(r["company"].lower())}"><a href="{e(stock_pages.path("IN", r["symbol"]))}">{e(r["company"])}</a> '
                 f'<span class="muted small">{e(r["symbol"])}</span></td>'
                 f'<td data-v="{"" if r.get("pct") is None else r["pct"]}">{_pct(r.get("pct"))}</td>'
                 f'<td data-v="{"" if r.get("prev_pct") is None else r["prev_pct"]}">{_pct(r.get("prev_pct"))}</td>'
                 + _change_cell(r) +
                 f'<td class="l" data-v="{e(r["status"])}">{e(r["status"])}</td>'
                 f'<td data-v="{e(r["quarter"])}">{e(day_text(r["quarter"]))}</td>'
                 f'<td data-v="{e(filed)}">{e(day_text(filed)) or "–"}</td></tr>')
    thead = ("<tr>" + _th("Company", "text", left=True) + _th("Stake", first="descending") + _th("Quarter before") + _th("Change")
             + _th("Status", "text", left=True) + _th("Filing quarter", "text") + _th("Filed", "text") + "</tr>")
    bits = [f"{held} compan{'y' if held == 1 else 'ies'} above 1%"]
    if got["new"]:
        bits.append(f"{got['new']} new since the quarter before")
    if got["exited"]:
        bits.append(f"{got['exited']} no longer above 1%")
    asof = (f"as of {e(day_text(got['filed']))}" if got.get("filed") else "in the latest filings")
    body = (crumbs_html + f"<h1>{e(name)} <span class=\"muted\">holdings above 1%</span></h1>"
            f'<p data-asof>Holdings above 1% in each company\'s latest filing, {asof}; smaller holdings are not shown.</p>'
            f'<p class="muted">{e(name)} {HOLDS} of these listed companies in India: {e(", ".join(bits))}'
            + (f" · newest filing {e(day_text(got['filed']))}" if got.get("filed") else "") + ".</p>")
    body += _summary(got)
    if rows:
        body += (f'<section class="card" data-holdings><h2>Companies</h2><div class="cotbl inv"><table class="sortable" data-sortable '
                 f'aria-label="{e(name)}: companies above 1%"><thead>{thead}</thead><tbody>{rows}</tbody></table></div>'
                 '<p class="muted small">Stakes are percentages of each company\'s shares, as filed. The change is in percentage points against '
                 'the company\'s filing for the quarter before. Tap a column\'s name to sort by it.</p></section>')
    else:
        body += '<p class="note">No company\'s latest filing names this person above 1% now.</p>'
    body += (f'<section class="card" data-cta><h2>Follow {e(name)}\'s filings</h2><p>Sign in to follow this holder: StratLab sends you a '
             "message when a company's new shareholding filing lists them, with the stake and its change. Following is on the Basic plan.</p>"
             f'<div class="ctas"><a class="btn" rel="nofollow" href="{e(app)}">Follow this holder (needs sign-in)</a>'
             f'<a class="btn ghost" href="{e(site)}{path()}">Every investor listed</a></div></section>'
             f'<details class="how"><summary>How this page is made</summary><p>{e(METHOD)}</p></details>'
             f'<p class="note">{e(FACTS_LINE)} <a href="{e(site)}/help#feedback">Report an error</a>.</p>')
    return stock_pages._page(head, app, body, src="investor").replace("</body>", _script() + "</body>", 1)


def directory() -> str:
    e = html.escape
    site = settings.PUBLIC_SITE_URL
    rows = people()
    canonical = site + path()
    title = page_title("Investors in India: named holders above 1%")
    desc = (f"Individuals named above 1% in the most listed companies' latest shareholding filings in India, with each one's companies and "
            "changes. Facts from filings, not advice.")
    _crumb_line, crumbs_ld = stock_pages._crumbs([("Investors", path())])
    newest = max((r["filed"] for r in rows if r.get("filed")), default=None)
    ld = stock_pages._ld({"@context": "https://schema.org", "@type": "ItemList", "name": "Individuals named above 1% in listed companies in India",
                          "url": canonical, "numberOfItems": len(rows),
                          "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": r["name"], "url": site + path(r["slug"])}
                                              for i, r in enumerate(rows)]}) + crumbs_ld
    head = stock_pages._head(title, desc, canonical, extra=ld + STYLE)
    body = (f"<h1>Investors <span class=\"muted\">named above 1% in India</span></h1>"
            f'<p class="muted">People named as holding above 1% in the latest shareholding filings of at least {MIN_COMPANIES} listed companies '
            f"in India, those named in the most companies first" + (f" · newest filing {e(day_text(newest))}" if newest else "")
            + ". Facts as filed, not advice.</p>")
    if rows:
        body += _strip(rows)
        trs = "".join(f'<tr><td data-v="{e(r["name"].lower())}"><a href="{e(path(r["slug"]))}">{e(r["name"])}</a></td>'
                      f'<td data-v="{r["companies"]}">{r["companies"]}</td><td data-v="{e(r["filed"] or "")}">{e(day_text(r["filed"])) or "–"}</td></tr>'
                      for r in rows)
        body += ('<section class="card" data-investors><h2>Investors</h2><div class="cotbl inv"><table class="sortable" data-sortable '
                 'aria-label="Investors named above 1%"><thead><tr>' + _th("Name", "text", left=True)
                 + _th("Companies above 1%", first="descending") + _th("Newest filing", "text") + f"</tr></thead><tbody>{trs}</tbody></table></div>"
                 '<p class="muted small">Tap a column\'s name to sort by it.</p></section>')
    else:
        body += '<p class="note">No shareholding filings have been read yet.</p>'
    body += (f'<details class="how"><summary>Who is listed</summary><p>{e(INDEX_METHOD)}</p></details>'
             f'<div class="ctas"><a class="btn" rel="nofollow" href="{e(site)}/invest/holders">Search any holder in the app (needs sign-in)</a></div>'
             f'<p class="note">{e(FACTS_LINE)}</p>')
    # no breadcrumb line over the h1: "Investors" over "Investors" says the page's name twice (as the themes' directory, LIVE9A-020)
    return stock_pages._page(head, f"{site}/invest/holders", body, src="investor").replace("</body>", _script() + "</body>", 1)


def not_found() -> str:
    site = settings.PUBLIC_SITE_URL
    head = stock_pages._head(page_title("Investor not found"), "No investor at this address.", site + path(), robots="noindex,follow")
    return stock_pages._page(head, None, f'<h1>No investor at this address</h1><p><a href="{path()}">See every investor listed</a></p>', src="investor")


def _missing():
    return HTMLResponse(not_found(), status_code=404, headers={"Cache-Control": MISSING_CACHE, "X-Robots-Tag": "noindex"})


@router.get("/investors")
@router.get("/investors/", include_in_schema=False)
def investors_root():
    return RedirectResponse(path(), status_code=301, headers={"Cache-Control": CACHE})


@router.get("/investors/in")
@router.get("/investors/in/", include_in_schema=False)
def investors_index():
    return HTMLResponse(directory(), headers={"Cache-Control": CACHE})


@router.get("/investors/sort.js")
def sort_js():
    return Response(SORT_JS, media_type="text/javascript; charset=utf-8", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/investors/{region}/{slug}")
def investor_page(region: str, slug: str):
    if region != "in" or not SLUG.match(slug or "") or len(slug) > 80:
        return _missing()
    person = find(slug)
    if not person:
        return _missing()
    return HTMLResponse(render(person, holdings_of(person)), headers={"Cache-Control": CACHE})


# ---------- the app's side: a listed person's spellings, for "Follow this holder" (Invest > Named holders) ----------
@api_router.get("/invest/investors/{slug}")
def investor_names(slug: str, profile=Depends(current_profile)):
    """The person at a public investor page, as the app's holder search names them: their label and every spelling put together."""
    if not SLUG.match(slug or "") or len(slug) > 80:
        err(404, "not_found", "No investor at this address.")
    person = find(slug)
    if not person:
        err(404, "not_found", "No investor at this address.")
    return ok({"slug": person["slug"], "label": person["name"], "names": person["keys"], "companies": person["companies"],
               "page": path(person["slug"])})


__all__ = ["router", "api_router", "people", "find", "holdings_of", "sitemap_rows", "merge_names", "compatible", "render", "directory"]
