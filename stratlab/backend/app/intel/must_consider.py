"""deck119 (LIVE20A-011): the recall pass for a theme's membership. Two sources of must-consider companies:

1. index / ETF lists stored as data (app/data/must_consider.json), matched to a theme by region and name;
2. segment disclosure: a company with at least SEGMENT_MIN_PCT of revenue in a segment that says the theme's words (theme_data.theme_segment's
   rule, over the companies whose segments are stored).

A must-consider company missing from the theme's map is (a) added to the map's candidates on the next run (with_must: the deck pipeline then
reads its words and checks it like any other candidate) and (b) reported (missing_report: kept with the dive, listed in Admin -> Decks and library).
Facts only: it says a company is on a list or discloses the share, never that it belongs."""
from __future__ import annotations

import json
import re
from pathlib import Path

SEGMENT_MIN_PCT = 25.0
POOL_BATCH = 100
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
    """(symbol, name, segments) for up to `limit` symbols whose business segments are stored (stored reads only). rel216: India's only: the reads
    kept under a bare symbol are Indian companies', and a US company of the same symbol (IEX) was offered to a theme on them."""
    if region != "IN":
        return
    from .. import db, deepdive
    syms = [s for s in symbols][:limit]
    # us211: the companies' stored reads a hundred in one call, not one or two round trips each (1,500 a theme's first build of the day)
    for i in range(0, len(syms), POOL_BATCH):
        part = syms[i:i + POOL_BATCH]
        try:
            raw = db.get_settings([deepdive._key(s) for s in part])
        except Exception as e:
            print("must consider: stored reads not read together:", type(e).__name__, str(e)[:100])
            raw = None
        for s in part:
            try:
                d = (deepdive.stored(s) if raw is None else deepdive.stored_from(raw.get(deepdive._key(s)))) or {}
                segs = (d.get("business") or {}).get("segments")
            except Exception:
                continue
            if segs:
                yield s, (d.get("name") or s), segs


def wanted(region: str, theme: str, words: set, pool=None, described=None, layers=()) -> list[dict]:
    """Every must-consider company for a theme: the stored lists', the segment pass's (pool given) and the description pass's (depth184:
    `described` given, with the map's layer names `layers`), one entry per symbol."""
    got = {x["symbol"]: x for x in must_for(region, theme)}
    for x in segment_recall(words, pool or ()):
        got.setdefault(x["symbol"], {"symbol": x["symbol"], "name": x["name"], "source": "segment disclosure", "why": x["why"]})
    for x in described_recall(theme, described or (), layers):
        got.setdefault(x["symbol"], {"symbol": x["symbol"], "name": x["name"], "source": "own description", "why": x["why"]})
    return list(got.values())


# ---------- depth184: the description pass ----------
# The owner's "Air conditioners (room ACs and cooling components) in India" (11 Dec): 7 members, while LG Electronics India, Johnson
# Controls-Hitachi Air Conditioning India and Whirlpool of India, whose own descriptions name air conditioners, were never read for it: a
# theme no official industry is the core of has its members from the AI map alone. Listed companies whose own stored description names the
# theme's product (a phrase of the theme's name, or of a map layer's name that carries a word of it or an acronym) are added as candidates the
# placement and the membership checks then confirm or leave unconfirmed, the largest by market value first, at most DESCRIBED_MAX a run
DESCRIBED_MAX = 25
DESCRIBED_HEAD = 1000         # the opening of a description read for the product: where a company says what it does
DESCRIBED_SCAN = 8000         # stored descriptions read at most in one run (bounded work, stored data only)
_REGION_WORDS = {"india", "indian", "us", "usa", "united", "states", "america", "american", "global", "world"}


_SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ies", "es", "s", "ed")
# fix188: the generic head nouns a theme's name may qualify ("goods" of "Capital goods"), and the words that join a name's parts
_PRODUCT_HEADS = {"goods", "products", "services"}
_JOINING = {"and", "or", "of", "the", "for", "in", "to", "with", "by", "on", "from"}


def _stem(w: str) -> str:
    """A word's stem for the description pass: its ending off, whole otherwise ("conditioners" and "conditioning" one, "motorcycles" and
    "motorcycle" one, never "motors" with them)."""
    w = w.lower()
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            w = w[:-len(suf)]
            break
    return w[:-1] if w.endswith("e") and len(w) >= 5 else w


def product_phrases(theme: str, layers=()) -> list[dict]:
    """[{"words": [stems], "said": the phrase as written, "acronym": capitals or ""}]: the theme's product as its name says it (the words
    before a bracket, and each item inside it, "and" or a comma between them; a region and the joining words aside), each acronym the name
    spells out ("ACs" of "Air conditioners (room ACs ...)") with the words it stands for, and of the map's own layers' names ("Room AC
    brands", "Commercial HVAC and projects") each item that carries a word of the theme's or an acronym. A one-word item of the theme's
    name stands alone ("Cement"); a layer's only with a word of the theme's or as an acronym."""
    from .theme_base import NAME_GENERIC, name_acronyms
    theme = str(theme or "")
    head = re.split(r"\(", theme)[0]
    inside = re.findall(r"\(([^)]*)\)", theme)
    tw = {_stem(w) for w in re.findall(r"[A-Za-z]{2,}", theme) if w.lower() not in NAME_GENERIC and w.lower() not in _REGION_WORDS}
    out, seen = [], set()

    def add(item: str, of_theme: bool):
        words = [w for w in re.findall(r"[A-Za-z]+", item) if w.lower() not in NAME_GENERIC and w.lower() not in _REGION_WORDS]
        if not words:
            return
        # fix188 (the Capital goods theme, 12 Dec: ICICI Bank, Federal Bank, Tata Capital, IRFC, Motilal Oswal and CDSL recalled on "Capital",
        # Indraprastha Gas and Signature Global on the "National Capital Region" of Delhi, all then counted as its members): a word of the theme's
        # name that qualifies a generic head noun ("Capital" of "Capital goods", "Financial" of "Financial services") names no product alone:
        # the item is said whole, from its first word that names something to that head
        plain = [w for w in re.findall(r"[A-Za-z]+", item) if w.lower() not in _REGION_WORDS]
        if of_theme and len(plain) >= 2 and plain[-1].lower() in _PRODUCT_HEADS and not any(re.fullmatch(r"[A-Z]{2,5}s?", w) for w in words):
            first_ = next(i for i, w in enumerate(plain) if w in words)
            words = [w for w in plain[first_:] if w.lower() not in _JOINING]
        acr = next((w.rstrip("s") for w in words if re.fullmatch(r"[A-Z]{2,5}s?", w)), "")
        spelled = name_acronyms(acr, theme).get(acr) if acr else None
        stems = []
        for w in words:
            if acr and w.rstrip("s") == acr and spelled:
                stems += [_stem(x) for x in spelled]
            elif not re.fullmatch(r"[A-Z]{2,5}s?", w):
                stems.append(_stem(w))
        if not of_theme and not acr and not (len(stems) >= 2 and any(x in tw for x in stems)):
            return          # a layer's item: two words or more, one of them the theme's ("Two-wheeler component"), or an acronym
        if of_theme and len(stems) == 1 and len(stems[0]) < 4 and not acr:
            return
        k = (tuple(stems), acr)
        if k not in seen and (stems or acr):
            seen.add(k)
            # an acronym the theme's name spells out is said by its words, or by itself only as a count of the product ("ACs", never the
            # "AC" of "AC motors"); any other ("HVAC") as written
            out.append({"words": stems, "said": " ".join(words), "acronym": (acr + "s") if acr and spelled else acr})

    for item in [head] + [p for x in inside for p in re.split(r"\band\b|,|/|&", x)]:
        add(item, True)
    for name in layers or ():
        for item in re.split(r"\band\b|,|/|&", re.sub(r"\s*\((?:larger|smaller)\)$", "", str(name or ""))):
            add(item, False)
    return out


def qualifier_stems(theme: str) -> set[str]:
    """fix188: the stems (theme_data._stems' form) of the words of a theme's name that only qualify a generic head noun ("capital" of
    "Capital goods (India)"): they name the theme's product only with that head."""
    from .theme_data import _stems
    out: set[str] = set()
    for item in re.split(r"\band\b|,|/|&|\(|\)", str(theme or "")):
        plain = [w for w in re.findall(r"[A-Za-z]+", item) if w.lower() not in _REGION_WORDS and w.lower() not in _JOINING]
        if len(plain) >= 2 and plain[-1].lower() in _PRODUCT_HEADS:
            out |= _stems(" ".join(plain[:-1]))
    return out


def names_product(text: str, phrases: list[dict]) -> str:
    """The phrase of `phrases` the opening of a company's description says (its words one after the other, in any of their forms, or its
    acronym in capitals), as written in the theme's or layer's name; "" when it says none."""
    head = str(text or "")[:DESCRIBED_HEAD]
    ws = [_stem(w) for w in re.findall(r"[A-Za-z]+", head)]
    for p in phrases:
        st = p["words"]
        if st and any(ws[i:i + len(st)] == st for i in range(len(ws) - len(st) + 1)):
            return p["said"]
        if p["acronym"] and re.search(r"\b" + p["acronym"] + r"\b", head):
            return p["said"]
    return ""


def described_recall(theme: str, pool, layers=(), most: int = DESCRIBED_MAX) -> list[dict]:
    """[{symbol, name, phrase, why}] for the companies of `pool` (iterable of (symbol, name, description, market value)) whose own stored
    description names the theme's product (product_phrases, names_product), the largest by market value first, at most `most`."""
    phrases = product_phrases(theme, layers)
    if not phrases:
        return []
    hit = []
    for sym, name, about, cap in pool:
        said = names_product(about, phrases)
        if said:
            hit.append((-(cap or 0), str(sym).upper(), name or sym, said))
    hit.sort()
    return [{"symbol": s, "name": n, "phrase": p, "why": f"its own stored description names “{p}”"} for _c, s, n, p in hit[:most]]


def described_pool(region: str, rows, limit: int = DESCRIBED_SCAN):
    """(symbol, name, description, market value) for the listed companies of the index `rows` whose own description is stored (the shared
    store's theme:evidence entries, as the placement reads them), at most `limit` read; stored reads only, never a page."""
    from .. import db
    idx = {str(r.get("symbol") or "").upper(): r for r in rows or [] if isinstance(r, dict) and r.get("symbol")}
    if not idx:
        return
    pre = f"theme:evidence:{region}:"
    n = 0
    for k, raw in db.all_settings_with_prefix(pre):
        if n >= limit:
            break
        sym = k[len(pre):].upper()
        r = idx.get(sym)
        if r is None:
            continue
        n += 1
        try:
            about = (json.loads(raw) or {}).get("about") if isinstance(raw, str) else (raw or {}).get("about")
        except Exception:
            continue
        if about:
            yield sym, r.get("name") or sym, str(about)[:DESCRIBED_HEAD], r.get("market_cap")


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


def with_must(region: str, theme: str, out: dict, words: set | None = None, pool=None, described=None) -> dict:
    """The map `out` with each missing must-consider company added as a candidate of its first layer of official industries (else its first
    layer): {"ticker", "name", "base": True, "must": why}, so the placement and the membership checks read it on this run. A map with
    no layers is returned as it is."""
    layers = out.get("value_chain") or []
    if not layers:
        return out
    have = {str(c.get("ticker") or "").upper() for v in layers for c in v.get("companies") or []}
    have |= {str(c.get("ticker") or "").upper() for v in out.get("sub_themes") or [] for c in v.get("companies") or []}
    lnames = [v.get("layer") for v in layers if v.get("layer") and not v.get("official")]
    miss = [x for x in wanted(region, theme, words or set(), pool, described, lnames) if x["symbol"] not in have]
    if not miss:
        return out
    k = next((i for i, v in enumerate(layers) if v.get("official")), 0)
    layers = [dict(v) for v in layers]
    # fix188: and by which pass ("must_by"): a company only the description pass recalled is judged on its own principal business in the dive
    # (theme_data.recalled_out), never kept on a word its description says anywhere
    by = {"own description": "description", "segment disclosure": "segment"}
    layers[k]["companies"] = list(layers[k].get("companies") or []) + [
        {"ticker": x["symbol"], "name": x["name"], "base": True, "must": x["why"], "must_by": by.get(x.get("source") or "", "list")} for x in miss]
    return {**out, "value_chain": layers, "must_added": [x["symbol"] for x in miss]}
