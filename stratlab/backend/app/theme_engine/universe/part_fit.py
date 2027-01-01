"""ov266: whether a company is of the part it stands in. Two rules, over every theme, after the map's placement and the verdicts (`settle`):

1. Outside the theme. A part of the map whose own stored text says it holds companies that are not of the theme ("Quantum processor makers and unrelated
   product firms", "... and shell companies grouped only by the exchange's filing") is read company by company: one whose own words name the theme's product
   stays; every other is listed under "Outside the theme" with the reason, in no total, median, count or "largest". No company is sent to such a part by
   its official industry either (`mixed`, read by industry_layers).
2. Other. A company the map did not place in this part, whose official industry and own words both say nothing of the part's work, is listed in "Other":
   out of the part's median, total and "Highest". One whose own words say the whole name of another part is in that part (a city gas distributor among the
   gas importers), wherever the map put it. One whose own words say it has left the theme's business is in no total either.

Missing words never move a company: each rule reads what it says, and stands aside where it says nothing."""
from __future__ import annotations

import re
from collections import Counter

from ..contracts import LIST_ONLY, LayerDef
from . import classify as CL
from . import text as T
from .layers import GRAB_BAG, HALF, layer_id

OUTSIDE = "outside-the-theme"
OUTSIDE_NAME = "Outside the theme"
OTHER = "other"
OTHER_NAME = "Other companies"
KIN_MIN = 3
OTHER_MAX = 0.10               # the most of a theme's companies, or of their revenue, "Other" may hold (gates/membership M3)

# how the reason of a company left out of every total starts, and what the lists at the back say of such companies, and of one of them
R_OUT, R_NONE, R_LEFT = "the map's own text says its part holds companies outside the theme", "the theme's map placed it in none of its named parts", "its own words say it has left the business"
LISTED = {R_OUT: ("their own words say nothing of the theme's business", "its own words say nothing of the theme's business"),
          R_NONE: ("in no named part of the theme's map, and their own words say nothing of its business", "in no named part of the theme's map, and its own words say nothing of its business"),
          R_LEFT: ("their own words say they have left this business", "its own words say it has left this business")}

# a part's stored text that says its companies are not of the theme, never that it has none of them ("not a shell company", "unrelated to housing demand")
_KIND = r"(?:[\w’'-]+[ -]){0,4}(?:compan(?:y|ies)|firms?|members?|business(?:es)?|names?|players?|issuers?|makers?)\b"
_OUTSIDERS = re.compile(rf"(?<!not )(?<!no )\bunrelated\s+(?:small\s+and\s+)?{_KIND}|(?<!no )(?<!not a )(?<!not )\b(?:shell|blank[- ]che(?:ck|que))\s+compan(?:y|ies)\b|"
                        r"\bgrouped only by\b", re.I)
_CLAUSE = re.compile(r",?\s+(?:and|&|plus|with)\s+(?:unrelated\b|(?:shell|blank[- ]che(?:ck|que))\b).*$", re.I)
# a sentence that says the business it names is over ("is no longer a gas business")
_LEFT = re.compile(r"\b(?:is|are|was|were)?\s*no longer\s+(?:an?\b|in\b|engaged\b|the\b|carr|operat|manufactur|produc)[^.;]{0,80}", re.I)
# words of a part's name that say who owns it, how large or what kind of company it is: never its work
_NO_WORK = CL.work_stems("industrial maker makers manufacturer operator supplier provider company business financier lender finance financial industry other small large smaller "
                         "larger mid major leading integrated diversified specialty services service products product state owned government private own systems "
                         "solutions technology platform platforms equipment pan regional")


def outsiders_said(name: str, text: str = "") -> str:
    """The words of a part's own stored name or text that say it holds companies outside the theme; "" when none do."""
    for t in (str(name or ""), str(text or "")):
        if m := _OUTSIDERS.search(t) or _CLAUSE.search(t):
            return " ".join(m.group(0).split()).strip(" ,")
    return ""


def without_outsiders(name: str) -> str:
    """A part's name once the companies outside the theme are out of it ("Quantum processor makers"); whole where what is left names no business ("Holding")."""
    left = _CLAUSE.sub("", str(name or "")).rstrip(" ,")
    return left if len(left.split()) >= 2 else str(name or "")


def mixed(m: dict, theme: str) -> dict[str, str]:
    """{layer id: the words} of the map's parts that say so themselves. None in a theme of such companies."""
    if outsiders_said(theme):
        return {}
    return {layer_id(v["layer"]): w for v in (m or {}).get("value_chain") or [] if v.get("layer") and not v.get("official") and not GRAB_BAG.search(str(v["layer"]))
            and (w := outsiders_said(v["layer"], v.get("description")))}


def _own(c) -> str:
    """What the company says of itself; "" for the line written from its filings' titles, which says no business."""
    t = T.own_words(c.about or c.map_what or "").strip()
    return "" if t.startswith("From its own filings") else t


def _phrases(ctx, x) -> list[dict]:
    return [p for p in T.product_phrases(ctx.theme, [x.name]) if p["of"] == "layer" and p["words"]]


def names_theme(c, ctx) -> bool:
    """Whether its own words name the theme's product or say the word the theme is named for (its first: "quantum", "gold"), its own name aside (Quantum
    Corp stores data), or its name says the product whole ("Quantum Computing Inc.")."""
    ph, own = [p for p in ctx.phrases if p["of"] == "theme"], CL._blank_name(_own(c), c.name)
    first = next((T.stem(w) for w in re.findall(r"[A-Za-z]{3,}", ctx.theme) if T.stem(w) in T.word_set(ctx.theme)), "")
    return bool(T.find_phrase(own, ph, 10_000) or (first and first in T.word_set(own)) or T.find_phrase(c.name or "", [p for p in ph if len(p["words"]) >= 2]))


def part_work(x: LayerDef, ctx) -> set:
    """The words of a part's work. A word of the theme's own name is one only where no other part's name says it ("gas" in a theme of power, gas and water)."""
    mine = CL.work_stems(x.name)
    shared = set().union(*(CL.work_stems(y.name) for y in ctx.layers if _base(ctx, y.id) != _base(ctx, x.id)))
    return (CL.work_stems(" ".join([x.name] + list(x.includes))) - ctx.theme_words | (mine & ctx.theme_words - shared)) - _NO_WORK


def left_business(c, ctx) -> str:
    """The words in which a company says it has left the theme's business, or the business its official industry names; "" else."""
    named = ctx.theme_words | (CL.work_stems(" ".join(c.industry)) - _NO_WORK)
    for m in _LEFT.finditer(_own(c)[:T.DESCRIBED_HEAD]):
        if CL.work_stems(m.group(0)) & named:
            return " ".join(m.group(0).split())
    return ""


def _base(ctx, lid) -> str:
    """A part's name without its size word: the larger and the smaller half of one business are one part here."""
    x = ctx.layer(lid)
    return T.norm(HALF.sub("", x.name)) if x is not None else ""


def _home_of_kin(c, ctx, kin: dict, x: LayerDef) -> bool:
    """Whether other companies of its official industry are at home in `x`, as the map placed them: KIN_MIN of them, or more than in any other part."""
    at = Counter(kin.get(T.norm((c.industry or [""])[-1])) or {})
    at[_base(ctx, CL.mapped_layer(c, ctx))] -= 1
    n = at[_base(ctx, x.id)]
    return n >= KIN_MIN or n == max(at.values()) > 0


def other_part(c, ctx, x: LayerDef, kin: dict) -> LayerDef | None:
    """The core part whose whole name its own opening says, for a company in a part whose work that opening does not say; never out of the part most of its
    official industry's companies are in (a registrar "for asset management companies")."""
    if _home_of_kin(c, ctx, kin, x):
        return None
    op = T.whom_blanked(T.opening(_own(c), c.name))
    words = CL.work_stems(op)
    for y in ctx.layers:
        if y.id == x.id or y.role != "core" or len(y.name.split()) < 2 or not part_work(y, ctx):
            continue
        if re.search(rf"\b{re.escape(y.name)}\b", op, re.I) and not words & (part_work(x, ctx) - part_work(y, ctx)):
            return y
    return None


def said_work(text: str, ctx, x: LayerDef) -> bool:
    """Whether a text says part `x`'s work: two words of it, one of its items whole ("gas transmission"), or an item that is one word ("Timeshare")."""
    said = CL.work_stems(text) & part_work(x, ctx)
    alone = {next(iter(w)) for i in re.split(r"\s*(?:,|&|\band\b|\bor\b)\s*", HALF.sub("", x.name)) if len(w := CL.work_stems(i) - _NO_WORK) == 1}
    return len(said) >= 2 or bool(said & alone) or bool(T.find_phrase(text, _phrases(ctx, x), 10_000)) or _spelled_out(text, ctx, x)


def _spelled_out(text: str, ctx, x: LayerDef) -> bool:
    """Whether a text says in full what the part's name shortens ("Air Conditioners" of "Room AC brands", in a theme of air conditioners)."""
    return any(T.find_phrase(text, [{"of": "theme", "words": [T.stem(w) for w in words], "acronym": ""}], 10_000) for words in T.name_acronyms(x.name, ctx.theme).values())


def part_told(x: LayerDef, ctx) -> set:
    """The words of work only this part's description says ("household", "hygiene")."""
    return CL.work_stems(x.definition) - _NO_WORK - ctx.theme_words - set().union(
        *(CL.work_stems(f"{y.name} {y.definition}") for y in ctx.layers if y.id != x.id and _base(ctx, y.id) != _base(ctx, x.id)))


def _at_home(c, ctx, x: LayerDef, kin: dict) -> bool:
    """Whether its official industry is the theme's, or other companies of it are at home in the part: what it says in fewer words is then of the part too."""
    ind = T.norm((c.industry or [""])[-1])
    return bool(ind) and (any(ind == T.norm(i) for i in ctx.theme_industries) or _home_of_kin(c, ctx, kin, x))


def _a_few(hits: set) -> bool:
    return len(hits) >= 2 or any(len(w) >= 6 for w in hits)


def names_part(c, ctx, x: LayerDef, kin: dict) -> bool:
    """Whether its own words name the business of the part it stands in ("Checked in its own words"). Its part's work, as said_work reads it; or, for a company
    whose official industry is at home there, one word of that work or of the theme's name, what only the part's description says, or its official industry's own words. A company of
    another industry that says one word of a part (an electrical engineer's "fossil fuel" under fuel retail) names the word, not the business."""
    own, work = CL._blank_name(_own(c), c.name), part_work(x, ctx)
    if not own:
        return False
    if said_work(own, ctx, x):
        return True
    said = CL.work_stems(own)
    if not work:                   # a part named only for the theme and a kind of company: the theme's product is its business
        return names_theme(c, ctx)
    return _at_home(c, ctx, x, kin) and bool(said & (work | ctx.theme_words) or _a_few(said & part_told(x, ctx)) or said & (CL.work_stems(" ".join(c.industry[-1:])) - _NO_WORK))


def unlike(c, v, ctx, x: LayerDef, kin: dict) -> bool:
    """Whether its official industry and its own words both say nothing of part `x`'s work. Only for a company the map did not place there: the map's own
    reading stands."""
    own, ind = _own(c)[:600], (c.industry or [""])[-1]
    mapped = _base(ctx, CL.mapped_layer(c, ctx)) == _base(ctx, x.id)
    if mapped and c.kind_moved and v.role == "adjacent":       # listed there by its kind alone, a housing financier among the financiers of infrastructure
        mapped = bool((CL.work_stems(ind) - _NO_WORK) & CL.work_stems(x.name))
    if mapped or not part_work(x, ctx) or not own or not ind or _home_of_kin(c, ctx, kin, x):
        return False
    own = CL._blank_name(own, c.name)
    if CL.work_stems(CL.industry_says(ind)) & part_work(x, ctx) or said_work(own, ctx, x):
        return False
    # of the theme's own official industry, the words only this part's description says are read too ("household", "hygiene": a detergent maker), a long one or two
    hits = (CL.work_stems(own) | CL.work_stems(ind)) & part_told(x, ctx)
    return not (any(T.norm(ind) == T.norm(i) for i in ctx.theme_industries) and _a_few(hits))


def industry_kin(cands: dict, ctx) -> dict:
    """{official industry: {part, its halves as one: how many companies of it the map placed there}}."""
    out: dict = {}
    for c in cands.values():
        lid = CL.mapped_layer(c, ctx)
        if lid and c.industry and lid not in ctx.mixed:
            out.setdefault(T.norm(c.industry[-1]), Counter())[_base(ctx, lid)] += 1
    return out


def _with_room(verdicts: dict, cands: dict, ctx, sent: dict) -> None:
    """The largest of the companies `sent` to "Other" ({symbol: its part before}) go back where they stood while "Other" holds more than it may: a theme whose
    "Other" is a tenth of it says too little of its parts, and is not served."""
    core = {s for s, v in verdicts.items() if v.role == "core"}
    size = {s: CL.own_money(cands[s], ctx.region)[0] for s in core}
    over = lambda xs: len(xs) > OTHER_MAX * len(core) or sum(size[s] for s in xs) > OTHER_MAX * sum(size.values())          # noqa: E731
    left = sorted((s for s in sent if s in core), key=lambda s: (-size[s], s))
    while left and over({s for s in core if verdicts[s].layer == OTHER}):
        s = left.pop(0)
        verdicts[s].layer = sent.pop(s)
        verdicts[s].reasons = verdicts[s].reasons[:-1] + [f"its official industry and its own words say nothing of this part's work: it stays here, as “{OTHER_NAME}” would hold more than a tenth of the theme"]


def settle(verdicts: dict, cands: dict, ctx, ruled: set = frozenset()) -> dict:
    """Both rules on the verdicts, in place; `ruled`: the companies a rule on their own sales or business placed (classify.settled_part), which stand. The parts they add are the theme's (ctx.layers). Returns {symbol: (rule, part before)}."""
    kin, moved, sent = industry_kin(cands, ctx), {}, {}
    for s, v in verdicts.items():
        x, c = ctx.layer(v.layer), cands[s]
        if x is None or v.role not in ("core", "adjacent", "conglomerate_segment"):
            continue
        said = ctx.mixed.get(layer_id(c.map_layer)) if c.map_layer else None
        if said and not names_theme(c, ctx):
            moved[s] = (OUTSIDE, x.id)
            v.role, v.layer = "adjacent", OUTSIDE
            v.reasons = [f"{R_OUT} (“{said}”), and nothing it says of itself names “{ctx.theme_name or ctx.theme}”: "
                         "listed outside the theme, in no total"]
        elif x.id in ctx.mixed and not names_theme(c, ctx):    # (never by its official industry into such a part)
            moved[s] = (OTHER, x.id)
            v.role, v.layer = "adjacent", OTHER
            v.reasons = [f"{R_NONE}, and nothing it says of itself names “{ctx.theme_name or ctx.theme}”: listed, in no total"]
        elif gone := left_business(c, ctx):
            moved[s] = ("left", x.id)
            v.role, v.layer = "adjacent", OTHER
            v.reasons = [f"{R_LEFT} (“{gone}”): listed, in no total"]
        elif x.role == "core" and (y := other_part(c, ctx, x, kin)):
            moved[s] = (y.id, x.id)
            v.layer = y.id
            v.reasons = list(v.reasons) + [f"its own words say “{y.name}”, and nothing of “{x.name}”'s work: placed there"]
        elif s not in ruled and v.role != "conglomerate_segment" and unlike(c, v, ctx, x, kin):
            sent[s] = x.id
            v.layer = OTHER
            v.reasons = list(v.reasons) + [f"its official industry (“{c.industry[-1]}”) and its own words say nothing of “{x.name}”'s work: listed in “{OTHER_NAME}”, "
                                           "in no part's median or ranking"]
    _with_room(verdicts, cands, ctx, sent)
    moved |= {s: (OTHER, was) for s, was in sent.items()}
    for s, v in verdicts.items():
        if v.quote and v.role in ("core", "adjacent", "conglomerate_segment"):
            x = ctx.layer(v.layer)
            v.of_part = x is not None and names_part(cands[s], ctx, x, kin)
    used = {v.layer for v in verdicts.values() if v.role in ("core", "adjacent", "conglomerate_segment")}
    order = len(ctx.layers)
    def shown(x):                  # a part that still says so in its name is a list: no median, share or rank of it
        name = without_outsiders(x.name) if x.id in ctx.mixed else x.name
        return x if name == x.name and not outsiders_said(name) else x.model_copy(update={"name": name, **({"min_members": LIST_ONLY} if outsiders_said(name) else {})})
    ctx.layers = [shown(x) if x.id in ctx.mixed else x for x in ctx.layers]
    if OTHER in used:
        ctx.layers = ctx.layers + [LayerDef(id=OTHER, name=OTHER_NAME, definition="Companies of the theme whose business is none of its parts.", order=order, min_members=LIST_ONLY)]
    if OUTSIDE in used:
        ctx.layers = ctx.layers + [LayerDef(id=OUTSIDE, name=OUTSIDE_NAME, role="adjacent", definition="Companies the theme's map holds whose own words say nothing of the theme.", order=order + 1, min_members=LIST_ONLY)]
    return moved
