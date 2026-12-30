"""The theme library (R19, owner 7 Nov: "if someone on that very day searches for the same theme we can directly provide it").

Every finished theme read (the AI map, its checked membership, the descriptions: what GET /research/sector answers) is kept once for
everyone in the shared store (computed.py, kind "theme"), keyed by the market, the theme's normalised name and the membership rules'
version (theme_base.RULES). Anyone searching the same theme, however they write it ("EV", "electric vehicles", "Electric Vehicle"),
gets that read at once: no AI call, no check run again. Market values are put in from the stored index as it is served (with_caps).

A stored read is served until someone presses Refresh (computed.refresh_gate) or the owner refreshes or removes it in Admin → Decks and library;
nothing expires on its own. A rules change is a new key.

Matching a search to a stored theme (`find`): the normalised name, then the aliases each entry has gathered (every way it was searched
for and the AI map's own name), then a close spelling only above a high bar, word by word (`close`). Never a different theme: "private
banks" is not "public banks", "IT services" is not "IT hardware"."""
import re
import threading
import time
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher

from .. import computed
from . import theme_base

KIND = "theme"
DIVE = "theme:dive"
FACTS = "theme:facts"
REGION_WORDS = {"IN": {"india", "indian", "indias", "bharat"}, "US": {"us", "usa", "american", "america", "united", "states"}}
FILLER = {"sector", "sectors", "industry", "industries", "theme", "themes", "stocks", "stock", "companies", "company", "the", "of", "in", "space"}
WORDS = {"evs": "ev", "defense": "defence", "centre": "center", "centres": "center", "automobile": "automotive", "auto": "automotive", "autos": "automotive",
         "pharma": "pharmaceutical", "pharmaceuticals": "pharmaceutical", "chip": "semiconductor", "chips": "semiconductor",
         "psu": "public", "govt": "public", "government": "public", "renewables": "renewable", "telecommunication": "telecom",
         "telecommunications": "telecom", "fintech": "financial technology", "infra": "infrastructure"}
ALIASES = {"ev": "electric vehicle", "electric car": "electric vehicle", "electric mobility": "electric vehicle", "e mobility": "electric vehicle",
           "ai": "artificial intelligence", "green energy": "renewable energy", "clean energy": "renewable energy", "renewable": "renewable energy",
           "solar power": "solar energy", "solar": "solar energy", "oil gas": "oil and gas", "realty": "real estate", "fmcg": "consumer staple",
           "it": "it service", "information technology": "it service", "railway": "rail", "railway capex": "rail capex"}
CLOSE = 0.92                 # a close spelling: the whole name at least this alike...
CLOSE_WORD = 0.8             # ...and every word that differs this alike, same first letter, no digits
REFRESH_HOLD = 15 * 60       # a Refresh under way: the page is given the live work, not the stored read, for at most this long
_refreshing: dict = {}       # (region, name) -> when a Refresh started
_lock = threading.Lock()


def _sing(w: str) -> str:
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def normalise(q: str, region: str = "") -> str:
    """A theme's name as compared: case, accents, punctuation, plurals, spellings and filler words aside, and the market's own name
    dropped ("India defence" in India is "defence"); then the alias table ("ev" is "electric vehicle")."""
    t = unicodedata.normalize("NFKD", str(q or "")).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    words = re.sub(r"[^a-z0-9]+", " ", t).split()
    words = [x for w in words for x in WORDS.get(w, w).split()]
    if len(words) > 1:
        rest = [w for w in words if w not in REGION_WORDS.get(region, set())]
        words = rest or words
    if len(words) > 1:
        rest = [w for w in words if w not in FILLER]
        words = rest or words
    phrase = " ".join(_sing(w) for w in words)
    phrase = ALIASES.get(phrase, phrase)
    return phrase if phrase != "and" else ""


def close(a: str, b: str) -> bool:
    """Two normalised names close enough to be the same theme misspelt: the same number of words, the whole at least CLOSE alike, and
    each differing word at least CLOSE_WORD alike with the same first letter and no digits."""
    if a == b:
        return True
    wa, wb = a.split(), b.split()
    if len(wa) != len(wb) or min(len(a), len(b)) < 6 or SequenceMatcher(None, a, b).ratio() < CLOSE:
        return False
    for x, y in zip(wa, wb):
        if x == y:
            continue
        if len(x) < 4 or len(y) < 4 or x[0] != y[0] or any(c.isdigit() for c in x + y) or SequenceMatcher(None, x, y).ratio() < CLOSE_WORD:
            return False
    return True


def key_of(region: str, name: str) -> list:
    return [region, name, theme_base.RULES]


def find(region: str, q: str) -> dict | None:
    """The stored theme a search is for ({"id", "name", "label", ...}), or None: exact name, then an alias, then a close spelling."""
    n = normalise(q, region)
    if not n:
        return None
    ix = computed.index(KIND)["entries"]
    mine = [(hk, e) for hk, e in ix.items() if e.get("region") == region and (e.get("meta") or {}).get("rules") == theme_base.RULES]
    for test in (lambda e: (e.get("meta") or {}).get("q") == n, lambda e: n in ((e.get("meta") or {}).get("aliases") or []),
                 lambda e: any(close(n, a) for a in [(e.get("meta") or {}).get("q") or ""] + list((e.get("meta") or {}).get("aliases") or []))):
        got = [(hk, e) for hk, e in mine if test(e)]
        if len(got) == 1:
            hk, e = got[0]
            return {"id": hk, "name": (e.get("meta") or {}).get("q"), **e}
        if len(got) > 1:            # two stored themes alike: none is served rather than the wrong one
            return None
    return renamed(region, n, ix, mine)


def _older_named(region: str, n: str, ix: dict) -> list[dict]:
    """The entries kept under rules older than today's that a normalised search names: by their name, else by one of their aliases."""
    old = [e for e in ix.values() if e.get("region") == region and isinstance((e.get("meta") or {}).get("rules"), int)
           and (e.get("meta") or {})["rules"] < theme_base.RULES and (e.get("meta") or {}).get("q")]
    return [e for e in old if (e.get("meta") or {}).get("q") == n] or [e for e in old if n in ((e.get("meta") or {}).get("aliases") or [])]


def older_name(region: str, q: str, ix: dict | None = None) -> str | None:
    """The name of the one theme kept only under older rules that a search names, or None (none, or two alike)."""
    n = normalise(q, region)
    names = {(e.get("meta") or {})["q"] for e in _older_named(region, n, computed.index(KIND)["entries"] if ix is None else ix)} if n else set()
    return names.pop() if len(names) == 1 else None


# ops20 (live 13 Dec: "theme re-check: IN non bank lender: stopped, failed the same way twice: its read is not kept under today's rules",
# and the NBFC page served its 10 Dec read with BHEL in a core layer): the theme was kept as "non bank lender" (its aliases naming "non bank
# lender nbfc and housing finance") up to rules 81; the first read under rules 82 was kept from its label's search, which matched no entry
# under those rules, so under a new name, "non bank lender nbfc and housing finance", that carried none of the old name's aliases. From then
# on "non bank lender" found nothing under today's rules: its pages were served its older read, and its re-check kept each new read under
# the other name. A theme kept under older rules whose own aliases name a theme kept under today's rules by the same label is that theme
# renamed (`renamed`), and a new read is kept under the older name its search matches (`keep`), so a theme keeps its name across rules.
def renamed(region: str, n: str, ix: dict, mine: list) -> dict | None:
    """The theme kept under today's rules that an older-rules theme named by the search was renamed to: one whose name is among the older
    entries' names and aliases and whose label is theirs; None when there is none, or more than one."""
    olds = _older_named(region, n, ix)
    if not olds:
        return None
    links = {str((e.get("meta") or {}).get("q") or "") for e in olds} | {str(a) for e in olds for a in (e.get("meta") or {}).get("aliases") or []}
    labels = {" ".join(str(e.get("label") or "").lower().split()) for e in olds} - {""}
    got = [(hk, e) for hk, e in mine if (e.get("meta") or {}).get("q") in links and (e.get("meta") or {}).get("q") != n
           and " ".join(str(e.get("label") or "").lower().split()) in labels]
    if len({(e.get("meta") or {}).get("q") for _, e in got}) != 1:
        return None
    hk, e = max(got, key=lambda x: float(x[1].get("at") or 0))
    return {"id": hk, "name": (e.get("meta") or {}).get("q"), **e}


def older(region: str, q: str) -> dict | None:
    """r66e (LIVE12A-001/002: after a rules bump every stored theme missed `find`, so its first visit waited on a whole re-check, "Checking
    each company against its own description…" for 90 s, and the public pages kept the entry stored under the older rules with nothing saying
    so): the newest entry stored under rules older than today's for this search, matched as `find` matches, as {"entry", "payload", "at",
    "name", "rules", "hk"}; None when an entry under today's rules is stored (it is served, or a Refresh of it is under way) or none matches."""
    n = normalise(q, region)
    if not n or find(region, q) is not None:
        return None
    ix = computed.index(KIND)["entries"]
    mine = [(hk, e) for hk, e in ix.items() if e.get("region") == region and isinstance((e.get("meta") or {}).get("rules"), int)
            and (e.get("meta") or {})["rules"] < theme_base.RULES and (e.get("meta") or {}).get("q")]
    for test in (lambda e: (e.get("meta") or {}).get("q") == n, lambda e: n in ((e.get("meta") or {}).get("aliases") or []),
                 lambda e: any(close(n, a) for a in [(e.get("meta") or {}).get("q") or ""] + list((e.get("meta") or {}).get("aliases") or []))):
        got = [(hk, e) for hk, e in mine if test(e)]
        names = {(e.get("meta") or {}).get("q") for _, e in got}
        if len(names) > 1:          # two stored themes alike: none is served rather than the wrong one
            return None
        if got:
            hk, e = max(got, key=lambda x: ((x[1].get("meta") or {})["rules"], float(x[1].get("at") or 0)))
            kept = computed.get_hk(KIND, hk) or {}
            payload = (kept.get("value") or {}).get("payload")
            if not isinstance(payload, dict):
                return None
            return {"entry": e, "payload": payload, "at": e.get("at"), "name": (e.get("meta") or {})["q"], "rules": (e.get("meta") or {})["rules"],
                    "hk": hk, "q": (kept.get("value") or {}).get("q") or (e.get("meta") or {})["q"]}
    return None


def refreshing(region: str, name: str) -> dict | None:
    """The Refresh under way for a stored theme ({"at", "by"}), or None."""
    with _lock:
        t = _refreshing.get((region, name))
        if t is not None and time.time() - t["at"] > REFRESH_HOLD:
            _refreshing.pop((region, name), None)
            return None
        return t


def mark_refreshing(region: str, name: str, on: bool = True, by: str | None = None) -> None:
    with _lock:
        if on:
            _refreshing[(region, name)] = {"at": time.time(), "by": by}
        else:
            _refreshing.pop((region, name), None)


def stored(region: str, q: str) -> dict | None:
    """The stored read for a search, as {"entry", "payload", "at"}, or None (not stored, or a Refresh of it is under way)."""
    e = find(region, q)
    if e is None or refreshing(region, e["name"]):
        return None
    got = computed.get(KIND, key_of(region, e["name"]))
    if got is None or not isinstance((got.get("value") or {}).get("payload"), dict):
        return None
    return {"entry": e, "payload": got["value"]["payload"], "at": got.get("at"), "name": e["name"]}


def complete(payload: dict) -> bool:
    """A read worth keeping for everyone: the AI map written, every check done, nothing still being worked on."""
    p = payload.get("placements") or {}
    return bool(float(payload.get("generated_at") or 0)) and payload.get("ai") is None and bool(p.get("checked")) and not p.get("pending")


def members(payload: dict) -> int:
    return len({c.get("ticker") for grp in (payload.get("value_chain") or []) + (payload.get("sub_themes") or [])
                for c in grp.get("companies") or [] if c.get("ticker")})


# e82 (LIVE18A-002: "Quantum computing", built on first open, public on /themes within 6 minutes as 386 companies, 383 of them added by
# the broad computer-hardware industries the AI picked (Apple, Palo Alto Networks, Logitech), 189 not checked): a theme's own read is
# offered on the public pages only once it passes a minimum quality gate: its membership check done (no more than GATE_UNCHECKED of its
# companies not checked yet, the dive's count) and, for a theme whose official industries were picked by the AI or by words (never the
# curated table), its companies not almost all brought by those industries alone (the AI's own layers hold at least GATE_MAP_SHARE of them
# once the theme has GATE_BROAD_MIN companies or more)
GATE_UNCHECKED = 0.10
GATE_MAP_SHARE = 0.05
GATE_BROAD_MIN = 100
# e85 (LIVE21A-001: Quantum computing back on /themes after Release 84, "66 description-verified, 318 industry-supported, 0 not checked",
# "Other quantum computing companies" 221 of 386, Otis, GameStop and NerdWallet in its layers: it passed because a company kept on its
# official industry counts as checked): a theme is offered only once at least GATE_EVIDENCED of its companies are in it on evidence of the
# theme's work, their own words (description-verified) or the theme's own list (list-supported), never an industry label alone. The bar,
# against the 53 public pages of 20 Nov: Quantum computing 17%, the next Restaurants 45% (before its words are read again), Steel and
# metals 64%, every India page 77% or more
GATE_EVIDENCED = 0.40


def broad_industries(payload: dict) -> bool:
    """e82: whether a read's companies come almost all from official industries the AI (or the theme's words) picked, not the curated table:
    GATE_BROAD_MIN companies or more, fewer than GATE_MAP_SHARE of them in the AI's own layers."""
    p = payload.get("placements") or {}
    if p.get("industries_by") not in ("ai", "words", "pending"):
        return False
    vc = payload.get("value_chain") or []
    every = {c.get("ticker") for v in vc for c in v.get("companies") or [] if c.get("ticker")}
    own = {c.get("ticker") for v in vc if not v.get("official") for c in v.get("companies") or [] if c.get("ticker")}
    return len(every) >= GATE_BROAD_MIN and len(own) < GATE_MAP_SHARE * len(every)


def gate_why(meta: dict, pub: dict | None, payload: dict | None = None, unchecked: int | None = None, broad: bool | None = None) -> str:
    """e82: why a stored theme is not offered on the public pages yet ("" when it is): its dive's count not kept yet, more than
    GATE_UNCHECKED of its companies not checked, or its companies almost all from broad industries the AI picked.
    e83 (LIVE19A-001: Quantum computing still on /themes after Release 81, "386 companies ... 92 not checked" (24%), its entry kept before
    the gate and so "judged on the dive count only", and that count only of the companies its page leaves out: the 92 are listed): every
    entry is judged in full, an old one too: "broad" from its stored read (`payload`, or `broad` worked out from it) where its index entry
    has none, and the companies not
    checked are the dive's own tally of them (the kept count's "unchecked", or `unchecked` read from the dive), listed or not."""
    if "broad" in meta:
        broad = meta.get("broad")
    elif broad is None:
        broad = broad_industries(payload) if isinstance(payload, dict) else False
    if broad:
        return "its companies come almost all from broad official industries, not from evidence of the theme's work"
    # e85 (LIVE21A-001): its companies on evidence of the theme's work (the dive's tally: description-verified and list-supported)
    ev, of = (pub or {}).get("evidenced") if isinstance(pub, dict) else None, (pub or {}).get("tallied") if isinstance(pub, dict) else None
    if isinstance(ev, int) and isinstance(of, int) and of and ev < GATE_EVIDENCED * of:
        return f"only {ev} of its {of} companies in it on their own words or the theme's own list"
    if not isinstance(pub, dict) or not isinstance(pub.get("all"), int):
        # no count kept with a dive: judged on the dive's own tally where one is kept (`unchecked`, `total`), else nothing to judge it by
        # (its page shows no tally either: e83, the index never held "broad" before this release, so no entry was ever judged here)
        total = (pub or {}).get("total") if isinstance(pub, dict) else None
        if isinstance(unchecked, int) and isinstance(total, int) and total and unchecked > GATE_UNCHECKED * total:
            return f"{unchecked} of its {total} companies not checked yet"
        return ""
    left = sum(int(n) for why, n in pub.get("unlisted") or [] if why == "not checked yet")
    tallied = pub.get("unchecked") if isinstance(pub.get("unchecked"), int) else unchecked
    n = max(left, tallied) if isinstance(tallied, int) else left
    if pub["all"] and n > GATE_UNCHECKED * pub["all"]:
        return f"{n} of its {pub['all']} companies not checked yet"
    return ""


def keep(region: str, q: str, payload: dict, by: str | None = None, name: str | None = None) -> bool:
    """Keep a finished read for everyone, under the stored theme the search matched (so its aliases grow), else the theme kept under older
    rules it names (ops20: a theme keeps its name across rules), else a new one. `name`: under that theme's name, whatever the search
    matches (the re-check making that theme current)."""
    if not complete(payload):
        return False
    e = find(region, name or q)
    if name and e and e["name"] != name:
        e = None
    name = name or (e["name"] if e else older_name(region, q) or normalise(q, region))
    if not name:
        return False
    busy = refreshing(region, name)
    if busy and float(payload.get("generated_at") or 0) < busy["at"]:
        return False                # the read from before the Refresh: the new one is still being written
    by = by or (busy or {}).get("by")
    aliases = set((e.get("meta") or {}).get("aliases") or []) if e else set()
    if e is None:                   # r66e: the first entry under new rules keeps the ways the theme was searched for under the older ones
        for x in computed.index(KIND)["entries"].values():
            if x.get("region") == region and (x.get("meta") or {}).get("q") == name:
                aliases |= set((x.get("meta") or {}).get("aliases") or [])
    aliases |= {normalise(q, region), normalise(payload.get("sector") or "", region)}
    aliases.discard("")
    body = {k: v for k, v in payload.items() if k not in ("ai", "refresh_state")}
    kept = computed.put(KIND, key_of(region, name), {"payload": body, "q": q}, label=payload.get("sector") or q, region=region,
                        meta={"q": name, "aliases": sorted(aliases), "members": members(payload), "rules": theme_base.RULES,
                              "broad": broad_industries(payload),
                              "generated_at": float(payload.get("generated_at") or 0) or None}, by=by)
    mark_refreshing(region, name, False)
    return kept is not None


ALL_LIMIT = 120                    # nothing typed: every stored theme of the market (a list, read from the index in memory)


def suggest(region: str, q: str, limit: int | None = None) -> list[dict]:
    from .theme_market import foreign
    """Stored themes for the search box: the one this search is for first, then names starting with or containing what's typed; with
    nothing typed, every stored theme of the market, most searched first."""
    limit = limit or (8 if (q or "").strip() else ALL_LIMIT)
    n = normalise(q, region)
    ix = computed.index(KIND)["entries"]
    rows, seen = [], {}
    hit = find(region, q) if n else None
    for hk, e in ix.items():
        m = e.get("meta") or {}
        # LIVE11A-013: every stored theme the public pages list, the newest entry of each (a theme not read again since a rules bump keeps
        # its newest stored map, as public_themes.entries does): the app listed 4 "Ready to open" beside 29 public India theme pages
        if e.get("region") != region or not isinstance(m.get("rules"), int) or m["rules"] > theme_base.RULES:
            continue
        if foreign(str(e.get("label") or m.get("q") or ""), region):      # site87: a theme of the other market's country is never offered here
            continue
        key = str(m.get("q") or "").lower()
        if key in seen and seen[key] >= m["rules"]:
            continue
        if key in seen:
            rows = [r for r in rows if str(r[2].get("q") or "").lower() != key]
        seen[key] = m["rules"]
        names = [m.get("q") or ""] + list(m.get("aliases") or []) + [str(e.get("label") or "").lower()]
        rank = 0 if hit and hit["id"] == hk else 1 if n and any(x.startswith(n) for x in names) else 2 if n and any(n in x for x in names) else 3 if not n else None
        if rank is None:
            continue
        rows.append((rank, -(e.get("hits") or 0), {"name": e.get("label") or m.get("q"), "q": m.get("q"), "region": region,
                                                   "at": m.get("generated_at"), "members": m.get("members"), "searched": e.get("hits") or 0}))
    rows.sort(key=lambda x: (x[0], x[1]))
    # the owner, December 2026 ("Non-bank lenders" twice): two stored searches whose theme is shown under one name are one theme to a reader; the first
    # of them stands (the one searched for, else the one searched most), and the other's search still opens its own map
    named: set = set()
    rows = [x for x in rows if (k := " ".join(str(x[2]["name"] or "").lower().split())) not in named and not named.add(k)]
    out = [r for _, _, r in rows[:limit]]
    for r in out:
        r["at"], r["day"] = updated_at(region, r)
    return out


def updated_at(region: str, row: dict) -> tuple[str | None, str | None]:
    """(when the stored map was written, its day in the market's own time zone): the date the theme's page says "Last updated" (LIVE7A-008:
    the list said "updated 12 Nov", when the entry was last kept again, for a map its page said was written on 7 Nov). An entry kept before
    the map's time was noted with it is read once for it."""
    t = row.get("at")
    if not t:
        got = computed.get(KIND, key_of(region, row.get("q") or ""), count=False) or {}
        t = float(((got.get("value") or {}).get("payload") or {}).get("generated_at") or 0) or None
    if not t:
        return None, None
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Asia/Kolkata" if region == "IN" else "America/New_York")
    return computed._iso(t), datetime.fromtimestamp(float(t), tz).date().isoformat()
