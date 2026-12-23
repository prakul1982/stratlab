"""A: recall (plan 3.3, builder A item 1). Candidates.py gives the map's companies, the theme's industries and the curated named members;
recall adds the companies those miss, from stored data only, each with its source and why:

- description recall (depth184's described_recall, rebuilt): listed companies whose stored description's opening names the theme's product
  (text.product_phrases of the theme's name, the map's layer names and the validated concept terms), largest first, at most DESCRIBED_MAX;
- segment recall (must_consider.segment_recall): a reported segment that says the theme's words with SEGMENT_MIN_PCT of revenue or more;
- must lists (must_consider.must_for): the stored index and ETF lists for the theme;
- a TF-IDF index over the stored descriptions and segment names (`Index`): a company whose description holds every word of a product phrase
  anywhere (not only at its opening, not only one after the other), ranked by TF-IDF, at most INDEX_MAX;
- industry kin (a theme no official industry is the core of): the largest companies of an official industry that most of the companies
  naming the product share, which say nothing of the product themselves. They are listed as recall gaps with the reason (Whirlpool of India:
  its stored description never names air conditioners), and classified like any other candidate.

The concept terms come from one AI call (`concept_terms`), validated: 1 to 4 words of letters, no generic or region word alone, at most
TERMS_MAX; with no answer, the theme's name and the map's layer names are the phrases.

Must-consider (M7): every index or must list entry, every segment of SEGMENT_MIN_PCT or more, and the top MUST_TOP of description and
segment recall; each gets a recall-report entry whose outcome roles.py states (in, excluded with why, or gap)."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

from . import text as T
from .candidates import Cand

DESCRIBED_MAX = 25
DESCRIBED_SCAN = 8000
INDEX_MAX = 10
KIN_MAX = 6
MUST_TOP = 10
TERMS_MAX = 12
SEGMENT_MIN_PCT = 25.0

TERMS_SYSTEM = """You expand a stock-market theme into the words its companies use for their own products and services.
Give the short terms (1 to 4 words each) a listed company of this theme would write in its own description for what it makes or sells:
product names, the product's own technical names and its common acronyms. No company or brand names, no general words such as
"products", "solutions" or "India", no wider categories that hold other products too. At most 12.
Reply with ONLY this JSON: {"terms": ["<term>"]}"""


def concept_terms(theme: str, m: dict, asker) -> list[str]:
    """The AI's concept terms for the theme, validated (see the module's note); [] with no answer."""
    layers = [str(v.get("layer") or "") for v in m.get("value_chain") or [] if v.get("layer") and not v.get("official")]
    got = asker("concept_terms", TERMS_SYSTEM, f"THEME: {theme}\nPARTS: {json.dumps(layers, ensure_ascii=False)}")
    out: list[str] = []
    for t in (got.get("terms") if isinstance(got, dict) else None) or []:
        t = " ".join(str(t or "").split())
        words = re.findall(r"[A-Za-z]+", t)
        if not t or not re.fullmatch(r"[A-Za-z][A-Za-z &/-]*", t) or not 1 <= len(words) <= 4:
            continue
        if all(w.lower() in T.GENERIC or w.lower() in T.REGION_WORDS for w in words):
            continue
        if len(words) == 1 and len(words[0]) < 4 and not words[0].isupper():
            continue
        if t.lower() not in {x.lower() for x in out}:
            out.append(t)
    return out[:TERMS_MAX]


# ---------- the TF-IDF index over stored descriptions and segment names ----------
def _tokens(text: str) -> list[str]:
    return [T.stem(w) for w in re.findall(r"[A-Za-z]{3,}", str(text or "")) if w.lower() not in T.GENERIC and w.lower() not in T.REGION_WORDS]


@dataclass
class Index:
    """A TF-IDF index: {symbol: {stem: weight}} with document frequencies. Built from {symbol: text}; pure and small (a description's opening
    and its segment names per company). `nightly` builds it from the store's descriptions; a build reads the kept one when given."""
    idf: dict = field(default_factory=dict)
    docs: dict = field(default_factory=dict)        # symbol -> {stem: tf-idf weight}, unit length
    n: int = 0

    @classmethod
    def build(cls, texts: dict[str, str]) -> "Index":
        tf: dict[str, dict] = {}
        df: dict[str, int] = {}
        for s, t in texts.items():
            toks = _tokens(t)
            if not toks:
                continue
            d: dict = {}
            for w in toks:
                d[w] = d.get(w, 0) + 1
            tf[s] = d
            for w in d:
                df[w] = df.get(w, 0) + 1
        n = len(tf)
        idf = {w: math.log((1 + n) / (1 + c)) + 1.0 for w, c in df.items()}
        docs = {}
        for s, d in tf.items():
            vec = {w: (1 + math.log(c)) * idf[w] for w, c in d.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            docs[s] = {w: round(v / norm, 6) for w, v in vec.items()}
        return cls(idf={w: round(v, 6) for w, v in idf.items()}, docs=docs, n=n)

    def to_json(self) -> dict:
        return {"idf": self.idf, "docs": self.docs, "n": self.n}

    @classmethod
    def from_json(cls, d: dict) -> "Index":
        return cls(idf=dict(d.get("idf") or {}), docs=dict(d.get("docs") or {}), n=int(d.get("n") or 0))

    def search(self, phrases: list[dict], most: int = INDEX_MAX, skip=()) -> list[tuple[str, float, str]]:
        """[(symbol, score, phrase said)] of the documents holding every stem of some phrase, by the TF-IDF weight of the stems they hold."""
        out = []
        skip = set(skip)
        for s, d in self.docs.items():
            if s in skip:
                continue
            best = None
            for p in phrases:
                st = [w for w in p["words"] if len(w) >= 3]
                if len(st) < 1 or not all(w in d for w in st):
                    continue
                score = sum(d[w] for w in st)
                if best is None or score > best[0]:
                    best = (score, p["said"])
            if best:
                out.append((s, round(best[0], 6), best[1]))
        out.sort(key=lambda x: (-x[1], x[0]))
        return out[:most]


def index_texts(pool) -> dict[str, str]:
    """{symbol: text} for the index from a description pool ((symbol, name, description, market value)) and its segments."""
    return {str(s).upper(): str(a or "")[:T.DESCRIBED_HEAD] for s, _n, a, _c in pool or () if a}


def nightly(region: str, store, rows=None) -> Index:
    """Build the market's index from the stored descriptions and keep it in the store (stage "universe", key ["index", region]); the
    admin job runs it nightly. Stored reads only."""
    pool = list(production_descriptions(region, rows))
    idx = Index.build(index_texts(pool))
    if store is not None:
        store.put("universe", ["index", region], idx.to_json(), label=f"description index {region}", region=region)
    return idx


def kept_index(region: str, store) -> Index | None:
    got = store.get("universe", ["index", region]) if store is not None else None
    return Index.from_json(got) if isinstance(got, dict) else None


# ---------- production readers (stored data only) ----------
def production_descriptions(region: str, rows=None, limit: int = DESCRIBED_SCAN):
    """(symbol, name, description, market value) for the listed companies whose own description is stored (the shared store's
    theme:evidence entries, as v1's placement reads them), at most `limit`; stored reads only."""
    from ... import db
    if rows is None:
        from ...intel import theme_routes
        rows = theme_routes._routes().index_rows(region) or []
    idx = {str(r.get("symbol") or "").upper(): r for r in rows or [] if isinstance(r, dict) and r.get("symbol")}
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
            yield sym, r.get("name") or sym, str(about), r.get("market_cap")


def live_descriptions(region: str, rows, theme: str, m: dict, index: "Index | None", about=None, most: int = 4 * DESCRIBED_MAX):
    """The description pool on the live app: with the nightly index kept, only the companies it finds for the theme's phrases (words
    anywhere), their descriptions read through `about` (bounded: `most`); with none kept yet, the stored descriptions scanned as v1's
    placement scans them (production_descriptions)."""
    if index is None or not callable(about):
        return list(production_descriptions(region, rows))
    layers = [str(v.get("layer") or "") for v in (m or {}).get("value_chain") or [] if v.get("layer") and not v.get("official")]
    by = {str(r.get("symbol") or "").upper(): r for r in rows or [] if isinstance(r, dict) and r.get("symbol")}
    out = []
    found = index.search(T.product_phrases(theme, layers), most)
    try:                                        # us211: their stored descriptions read together (within the build's db.reading)
        from ... import db
        db.prefetch_settings([f"theme:evidence:{region}:{x[0]}" for x in found])
    except Exception as e:
        print("theme engine: descriptions not read together:", type(e).__name__, str(e)[:100])
    for sym, _w, _p in found:
        try:
            a = about(sym)
        except Exception:
            a = None
        if a:
            r = by.get(sym) or {}
            out.append((sym, r.get("name") or sym, str(a), r.get("market_cap")))
    return out


def production_segments(region: str, symbols):
    from ...intel import must_consider
    return must_consider.stored_pool(region, symbols)


# ---------- the recall pass ----------
@dataclass
class Recall:
    phrases: list = field(default_factory=list)
    terms: list = field(default_factory=list)
    must: dict = field(default_factory=dict)         # symbol -> (source, why): the must-consider set (M7)
    items: list = field(default_factory=list)        # [{symbol, source, why}] every recall hit, in order
    kin: list = field(default_factory=list)          # the industries the product's companies share


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def run(region: str, theme: str, m: dict, cands: dict[str, Cand], rows: list[dict], asker, descriptions=None, segment_pool=None,
        index: Index | None = None, must_lists=None, theme_industries=()) -> Recall:
    """Add recall's candidates to `cands` (each with its source and why) and say which are must-consider. `descriptions`: (symbol, name,
    description, market value) of the market's stored descriptions; `segment_pool`: (symbol, name, segments); `must_lists`: [{symbol, name,
    source, why}] (must_consider.must_for in production); `index`: a kept TF-IDF index (built from `descriptions` when None)."""
    from ...intel import must_consider as MC
    rc = Recall()
    rows_by = {str(r.get("symbol") or "").upper(): r for r in rows or [] if isinstance(r, dict) and r.get("symbol")}
    rc.terms = concept_terms(theme, m, asker)
    layer_names = [str(v.get("layer") or "") for v in m.get("value_chain") or [] if v.get("layer") and not v.get("official")]
    rc.phrases = T.product_phrases(theme, layer_names, rc.terms)
    head_phrases = [p for p in rc.phrases if p["of"] != "term"] or rc.phrases

    def cand(sym, name=""):
        sym = str(sym).upper()
        if sym not in cands:
            cands[sym] = Cand(symbol=sym, name=str(name or (rows_by.get(sym) or {}).get("name") or sym))
        return cands[sym]

    # must lists (index and ETF lists stored as data)
    for x in (must_lists if must_lists is not None else MC.must_for(region, theme)) or []:
        c = cand(x["symbol"], x.get("name"))
        src = "index_list" if "index" in str(x.get("source") or "").lower() or "etf" in str(x.get("source") or "").lower() else "must_list"
        c.add(src, x.get("why") or "on a stored must-consider list")
        rc.must[c.symbol] = (src, c.why[src])
        rc.items.append({"symbol": c.symbol, "source": src, "why": c.why[src]})
    for s, c in cands.items():
        if "must_list" in c.sources and s not in rc.must:
            rc.must[s] = ("must_list", c.why.get("must_list", ""))
            rc.items.append({"symbol": s, "source": "must_list", "why": c.why.get("must_list", "")})
    # description recall over the stored descriptions
    pool = list(descriptions or ())
    hits = []
    for sym, name, about, cap in pool:
        got = T.find_phrase(about, head_phrases) or T.find_phrase(about, rc.phrases)      # the theme's own words before a wider term
        if got:
            hits.append((-(_num(cap) or 0), str(sym).upper(), name, str(about)[got[1]:got[2]], got[0]["of"]))
    hits.sort()
    # the theme's own phrases first (a concept term widens recall, never crowds the theme's own product out)
    hits = [h for h in hits if h[4] != "term"] + [h for h in hits if h[4] == "term"]
    for k, (_c, sym, name, said, _of) in enumerate(hits[:DESCRIBED_MAX]):
        why = f"its own stored description names “{said}”"
        cand(sym, name).add("description_recall", why)
        rc.items.append({"symbol": sym, "source": "description_recall", "why": why})
        if k < MUST_TOP and sym not in rc.must:
            rc.must[sym] = ("description_recall", why)
    # segment recall over the stored segments
    words = set(MC.recall_words(theme, m.get("sector") or ""))
    seg_hits = MC.segment_recall(words, segment_pool or ()) if segment_pool is not None else []
    for k, x in enumerate(seg_hits):
        c = cand(x["symbol"], x.get("name"))
        c.add("segment_recall", x["why"])
        rc.items.append({"symbol": c.symbol, "source": "segment_recall", "why": x["why"]})
        if (k < MUST_TOP or x["pct"] >= SEGMENT_MIN_PCT) and c.symbol not in rc.must:
            rc.must[c.symbol] = ("segment_recall", x["why"])
    # the TF-IDF index: a product's words anywhere in the description
    idx = index if index is not None else Index.build(index_texts(pool))
    for sym, _score, said in idx.search(head_phrases, INDEX_MAX, skip=set(cands)):
        why = f"its stored description holds every word of “{said}”"
        cand(sym).add("description_index", why)
        rc.items.append({"symbol": sym, "source": "description_index", "why": why})
    # industry kin: a theme of no official industry; the industries most of the product's own companies are filed under
    if not theme_industries:
        about_of = {str(s).upper(): a for s, _n, a, _c in pool}
        named = [c for c in cands.values() if T.find_phrase(c.about or about_of.get(c.symbol) or c.map_what, head_phrases)]
        count: dict = {}
        for c in named:
            ind = c.industry or T.industry_path((rows_by.get(c.symbol) or {}).get("industry"))
            if ind:
                count[ind[-1]] = count.get(ind[-1], 0) + 1
        rc.kin = sorted(k for k, n in count.items() if n >= 2 and n * 2 >= len(named))
        if rc.kin:
            peers = [r for r in rows or [] if isinstance(r, dict) and r.get("symbol") and str(r["symbol"]).upper() not in cands
                     and (T.industry_path(r.get("industry")) or [""])[-1] in rc.kin]
            peers.sort(key=lambda r: (-(_num(r.get("market_cap")) or 0), str(r["symbol"])))
            for r in peers[:KIN_MAX]:
                ind = (T.industry_path(r.get("industry")) or [""])[-1]
                why = f"of the official industry “{ind}” most of the theme's own companies are filed under"
                cand(r["symbol"], r.get("name")).add("industry_kin", why)
                rc.items.append({"symbol": str(r["symbol"]).upper(), "source": "industry_kin", "why": why})
    return rc
