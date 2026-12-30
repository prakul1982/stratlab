"""A: every verdict checked before it becomes a decision (builder A item 3). The checks, in order:

1. listing and page status: a company no longer listed is excluded; one whose page can't be read is unconfirmed, reported as a data gap;
2. the quote verbatim: an AI quote that is not in the company's stored description is replaced by the sentence of its own words that names
   the product (when one does) or dropped, and a verdict left with no evidence is low confidence (never counted, M1);
2b. (r3m) another principal kind: a company whose own first business sentence states a principal business of another kind than the
   theme's (classify.other_kind, v1's reviewed PRINCIPAL_KINDS) is excluded (a supplier when its words say it supplies others), whatever
   placed it;
3. evidence for a counted role: a description quote naming the theme's product or its layer's work, a segment of the theme's business, the
   theme's own official industry, or a stored index list; else low confidence;
4. lens vetoes (rules.json "vetoes": a layer of one kind never holds a company whose words say another kind) and v1's kind_bar and
   lend_kind_bar, read as vetoes;
5. industry_far (depth184's feature): a core verdict with no description quote whose official industry is far from the theme's work is
   unconfirmed;
6. supplier: a core verdict whose own words name an input material, of an industry far from the theme's, and no product of the theme, is a
   supplier (Hindalco in Air conditioners);
5b. (rel225) unless one of its reported segments is the theme's own business (`theme_part`: ITC in Paper): then an adjacent participant;
7. the conglomerate rule: the theme's segment under SEGMENT_MAIN of revenue makes a conglomerate_segment member, counted by that segment;
   a principal segment of another business with the product only one line of a list makes it adjacent; a company filed as diversified with
   no segments stored is unconfirmed (data gap no_segments).
8. (tel182) another family's main business: a company still counted whole whose stated segment revenue is mostly another, unrelated lens
   family's, or (no split stated) whose official industry and own words both say another such family's business, is excluded (a supplier
   when its words say it supplies others): Telecom's map counted makers of transmission towers, transformers and chargers.

9. (place187) a stopped business: a company whose own opening says its business has stopped (classify.idle) is counted by nothing:
   excluded, whatever placed it (checked right after the quote);
10. (place187) another regulated lender: a company whose official industry is of a regulated lender family (a bank) that none of the
   theme's is (classify.other_regulated: a non-bank lenders' theme) is never counted: an adjacent participant, listed with its layer;
11. (place187) a layer of another way of earning (vet.NO_WORK, "Makers of their own products" in Software): a member of the theme's own
   official industry, of the family the theme's name says, goes to the core layer most of the map's companies of that industry are in; one
   whose own words make it the theme's but which the map reads as earning the theme's way only besides (its model's tags: Broadcom's
   software) is a conglomerate's segment there, counted by that segment once its segments are stored.
12. (strict188) official industry alone: a core verdict for a company of the theme's own official industry whose own words say it earns
   another way than the theme's companies and name none of the theme's work (classify.other_way; the map reads it the same way) is an
   adjacent participant in its map layer, or unconfirmed when the map placed it in no layer of its own; in a layer of another way of
   earning, rule 11 never moves it into a core layer by its official industry. Words that are silent leave the official industry's support.

`adversarial` is the second pass: the AI is asked to challenge the verdicts of the ADVERSARIAL_TOP largest counted companies by revenue and of
every verdict that conflicts with the company's industry; a challenge backed by a verbatim quote replaces the verdict, one without a quote
makes it low confidence (precision over recall: a disputed member is listed, never counted)."""
from __future__ import annotations

import json
import re

from . import text as T
from .candidates import Cand
from .classify import (MATERIALS, SEGMENT_MAIN, SEGMENT_MIN, Ctx, Verdict, best_layer, layer_moved_why, layer_work, value_chain_supplier,
                       work_stems)
from .layers import RULES, said
from .vet import NO_WORK

ADVERSARIAL_TOP = 20
COUNTED = ("core", "conglomerate_segment")


def _names_work(quote: str, ctx: Ctx, layer_id) -> bool:
    """Whether a quote names the theme's product (a product phrase) or its layer's work (a word of the layer's name or includes)."""
    if T.find_phrase(quote, ctx.evidence_phrases, 10_000):
        return True
    x = ctx.layer(layer_id)
    if x is None:
        return False
    return bool(T.word_set(quote) & T.word_set(" ".join([x.name, x.definition] + list(x.includes))))


def vetoes_of(c: Cand, ctx: Ctx, layer_id) -> list[str]:
    """The vetoes that bar this company from its layer: rules.json's (a layer name or the theme's name of one kind, the company's opening
    words of another) and v1's kind_bar and lend_kind_bar."""
    x = ctx.layer(layer_id)
    lname = x.name if x else ""
    # harness184: its own words (a parent's or group's businesses are not its own: Torrent Power, "a part of Torrent Group which has presence
    # across pharmaceutical, power and city gas distribution business", is no city-gas business)
    words = " ".join((T.own_words(c.about) if c.about else str(c.map_what or ""))[:T.DESCRIBED_HEAD].split()).lower()
    out = []
    for v in RULES["vetoes"]:
        if (said(v["layer"], lname) or said(v["layer"], ctx.theme)) and words and re.search(v["company"], words, re.I):
            out.append(v["why"])
    if x is not None:
        try:
            from ...intel import theme_base as B
            why, kind = B.kind_bar(lname, {"name": c.name, "what": c.map_what}, c.about or c.map_what or "", ctx.theme)
            if why and kind not in B.PART_KINDS:      # R214: Intel in a fabless part is misplaced, not out of Semiconductors
                out.append(why)
            lw = B.lend_kind_bar(lname, {"name": c.name, "what": c.map_what}, c.about or "")
            if lw:
                out.append(lw)
        except Exception as e:                  # a v1 predicate on a shape it never saw: no veto from it
            print("theme engine: v1 veto not read:", c.symbol, type(e).__name__, str(e)[:100])
    return out


def _opening(c: Cand) -> str:
    """harness184: a company's opening, as its business is read (T.opening over its own words): never a group's other businesses later in
    its whole description (Tech Mahindra's "The group manages 150 companies across 22 major industries, including ... automotive
    components ..." moved it into Automotive's component makers); the map's line when no description is stored."""
    return T.opening(T.own_words(c.about), c.name) if c.about else str(c.map_what or "")


def core_layer_for(c: Cand, ctx: Ctx, x0, quote: str = "") -> tuple[str, str] | None:
    """vet round 2: (core layer id, why) for a company whose own words make it the theme's though its map layer is adjacent: the core layer
    whose work its quote or opening says most (a word none of the adjacent layer's name says), else the core layer most of the map's
    companies of its official industry are in; None when neither says one."""
    bad = work_stems(" ".join([x0.name] + list(x0.includes))) if x0 is not None else set()
    words = work_stems(f"{quote} {_opening(c)}") - work_stems(c.name)
    best = None
    for y in ctx.layers:
        if y.role != "core":
            continue
        hit = words & (work_stems(" ".join([y.name] + list(y.includes))) - bad - ctx.theme_words)
        if hit and not vetoes_of(c, ctx, y.id) and (best is None or len(hit) > best[0]):
            best = (len(hit), y.id, f"counted in “{y.name}”, whose work its own words say ({', '.join(sorted(hit))})")
    if best:
        return best[1], best[2]
    lid = ctx.industry_layer.get(T.norm((c.industry or [""])[-1])) if c.industry else None
    y = ctx.layer(lid) if lid else None
    if y is not None and y.role == "core":
        return y.id, f"counted in “{y.name}”, where the map puts most companies of its official industry (“{c.industry[-1]}”)"
    return None


def replace_vetoed(c: Cand, ctx: Ctx, vetoed: str | None, quote: str = "") -> tuple[str, str] | None:
    """r1m: (layer id, why) of the layer a vetoed company's own words place it in instead: no veto bars it there and its quote or opening
    says a word of that layer's work none of the vetoed layer's name says (a gas pipeline company the map put with the power distributors
    is of "City gas distribution"); None when no layer is (it is then excluded)."""
    x0 = ctx.layer(vetoed)
    bad = work_stems(" ".join([x0.name] + list(x0.includes))) if x0 is not None else set()
    words = work_stems(f"{quote} {_opening(c)}")
    best = None
    for y in ctx.layers:
        if y.id == vetoed:
            continue
        hit = words & (work_stems(" ".join([y.name] + list(y.includes))) - bad)
        if hit and not vetoes_of(c, ctx, y.id) and (best is None or (len(hit), y.role == "core") > best[0]):
            best = ((len(hit), y.role == "core"), y.id, f"placed in “{y.name}”, whose work its own words say ({', '.join(sorted(hit))})")
    return (best[1], best[2]) if best else None


def strong_core(f: dict, x, ctx: Ctx) -> bool:
    """r1m: whether a company in an adjacent layer has strong words of its own that its business is the theme's: its own description
    names the theme's product as its principal business, in a sentence naming none of its adjacent layer's work, v1's rules don't read
    its principal business as another kind, and its official industry does not name that layer's work either."""
    if not (f.get("hit") and f.get("principal") and not f.get("term_only")) or f.get("v1_adjacent"):
        return False
    return not (work_stems(f"{f.get('quote') or ''} {(f.get('industry') or '').split(' > ')[-1]}") & layer_work(x, ctx))


_SEGMENT_FOR = re.compile(r"\b(?:chemicals?|machinery|machines?|equipment|tools?|software|services?|finance|trading|logistics|for)\b", re.I)


def theme_part(c: Cand, f: dict) -> str:
    """rel225 (the live Paper theme never named ITC, whose "Paperboards, Paper and Packaging" is one of its four segments): why a company of another
    industry is listed with the theme: a segment it reports is the theme's own business (never one that supplies it: "Paper chemicals"), too small
    a share of its revenue, or a share it doesn't state, to count it by. "" when it reports none."""
    seg = f.get("seg")
    if not seg or len(c.segments or []) < 2 or _SEGMENT_FOR.search(str(seg["name"])) or (f.get("largest") or {}).get("name") == seg["name"]:
        return ""
    share = f"{seg['pct']:g}% of its revenue" if seg.get("pct") is not None else "no share of revenue stored"
    return f"part of the theme by one of its {len(c.segments)} segments, “{seg['name']}” ({share}): listed with its layer, in no total"


def verify(v: Verdict, c: Cand, f: dict, ctx: Ctx, must_sources=()) -> Verdict:
    """The verdict checked (see the module's note); a new Verdict, the input untouched."""
    v = Verdict.from_json(v.to_json())
    # metal250: in a theme named for one metal, a company of another metal is none of its miners, whatever mining industry it is filed under
    from ...intel import theme_metal as TM
    how, why = TM.stands(ctx.theme, c.name, (c.industry or [""])[-1], c.about)
    if how == "other":
        v.role, v.confidence, v.layer = "excluded", "medium", None
        v.reasons.append(f"{why}: not of the theme, in no figure")
        return v
    if how == "unknown" and v.role in COUNTED:
        v.role, v.confidence = "unconfirmed", "low"
        v.reasons.append(f"{why}: listed, unconfirmed, in no figure")
        return v
    if how == "part" and v.role in COUNTED:
        v.role, v.confidence = "adjacent", "medium"
        v.reasons.append(f"{why}: listed with its layer, in no total")
        return v
    product = next((p["said"] for p in ctx.phrases if p["of"] == "theme"), ctx.theme)
    if f.get("unsaid_why") and not any(f["unsaid_why"] in r for r in v.reasons):
        v.reasons.append(f"{f['unsaid_why']}: its placement there is no evidence")
    # 1. listing and page status
    if c.listed is False:
        v.role, v.confidence, v.layer = "excluded", "high", None
        v.reasons.append("no longer on its market's list of companies")
        return v
    if c.page == "404":
        if "page_404" not in v.gaps:
            v.gaps.append("page_404")
        if v.role in COUNTED or v.role == "excluded":
            v.reasons.append("its page can't be read (not found): no figure of it is stored, so it is listed under review, never counted")
        v.role, v.confidence = "unconfirmed", "low"
        return v
    # 2. the quote verbatim
    if v.quote and not T.quote_in(v.quote, c.about or ""):
        if f.get("quote") and v.role in COUNTED + ("adjacent",):
            v.reasons.append("the answer's quote is not in its stored description; its own sentence is quoted instead")
            v.quote = f["quote"]
        else:
            v.reasons.append("the answer's quote is not in its stored description")
            v.quote = ""
    # 9. place187: its own opening says its business has stopped (classify.idle): counted by nothing, whatever placed it
    if f.get("idle") and v.role in COUNTED:
        v.role, v.confidence, v.layer = "excluded", "medium", None
        v.reasons.append(f"its own words say its business has stopped (“{f['idle'][:160]}”): not of the theme, in no figure")
        return v
    if v.role in ("supplier", "excluded", "unconfirmed") and not c.kind_out and not f.get("idle") and (part := theme_part(c, f)):
        v.role, v.confidence = "adjacent", "medium"
        v.layer = best_layer(c, ctx, f["seg"]["name"])
        v.reasons.append(part)
        return v
    # rel225: not of the theme by its own words, whatever its industry code or the map says (intel/theme_kinds.outside: a cannabis grower or a
    # seller of supplements filed under a drug maker's code)
    if c.kind_out and v.role in COUNTED + ("adjacent", "excluded", "unconfirmed"):
        if v.role in ("excluded", "unconfirmed"):        # rel236: the reason a reader needs, not the one that comes of the map's having moved it
            v.reasons.clear()
        v.role, v.confidence, v.layer = "excluded", "medium", None
        v.reasons.append(f"{c.kind_out}: not of the theme, in no figure")
        return v
    # 2b. r3m: its own first business sentence states a principal business of another kind than the theme's (other_kind): not of the
    # theme, whatever placed it (the map, the official industry, the AI); a supplier when its words say it supplies others
    ok = f.get("other_kind")
    if ok and v.role in COUNTED + ("adjacent",):
        v.role, v.confidence, v.layer = ("supplier" if f.get("supplier_says") else "excluded"), "medium", None
        v.quote = ok["line"] if T.quote_in(ok["line"], c.about or "") else v.quote
        v.reasons.append(f"its own first business sentence (“{ok['line'][:160]}”) states a principal business of {ok['kind']} "
                         f"(“{ok['said']}”), another kind than the theme's: not of the theme, in no figure")
        return v
    if v.role in COUNTED + ("adjacent",) and v.layer is None:
        v.layer = best_layer(c, ctx, v.quote)
    # 2c. vet round 2: a commodity processor in a branded-goods theme (Gujarat Peanut & Agri Products, a roller flour mill, a sugar and
    # ethanol maker) is an adjacent participant, listed with its layer, in no total, unless its own words name branded consumer goods
    if f.get("commodity") and v.role in COUNTED:
        v.role, v.confidence = "adjacent", "medium"
        v.reasons.append(f"its own words say it processes or trades a commodity (“{f['commodity']}”), never branded consumer goods, in a "
                         "theme whose companies earn on their brands: an adjacent participant, listed with its layer, in no total")
        return v
    # 3. vetoes: a layer (or theme) of one kind never holds a company whose own words say another
    if v.role in COUNTED + ("adjacent",):
        vt = vetoes_of(c, ctx, v.layer)
        if vt:
            v.vetoes += [x for x in vt if x not in v.vetoes]
            again = replace_vetoed(c, ctx, v.layer, v.quote)
            if again is None:
                v.reasons.append(f"vetoed: {vt[0]}")
                v.role, v.confidence, v.layer = "excluded", "medium", None
                return v
            v.reasons.append(f"vetoed from “{ctx.layer(v.layer).name if ctx.layer(v.layer) else v.layer}” ({vt[0]}); {again[1]}")
            v.layer = again[0]
    # 4. evidence for a counted role
    if v.role in COUNTED:
        ev_quote = bool(v.quote) and _names_work(v.quote, ctx, v.layer)
        seg = f.get("seg")
        ev_seg = bool(seg and seg.get("pct") is not None and seg["pct"] >= SEGMENT_MIN)
        ev_ind = bool(f.get("industry_theme")) and f.get("v1_placed", True)      # r1m (item 4): never alone for one v1 never placed
        ev_list = bool(set(must_sources) & {"index_list", "must_list"}) and not f.get("far")
        # the map's own placement in this layer, confirmed on its own words by v1's check (theme_check), with a verbatim quote
        ev_map = bool(v.quote) and c.map_verified and f.get("mapped_layer") is not None and v.layer == f.get("mapped_layer")
        strong = ev_quote or ev_seg or ev_ind or ev_map
        # 5. industry_far with no words of its own naming the product: a supplier when its words name an input, else listed only
        if f.get("far") and not strong:
            if part := theme_part(c, f):
                v.role, v.confidence = "adjacent", "medium"
                v.reasons.append(part)
            elif f.get("material") or f.get("supplier_says"):
                v.role, v.confidence = "supplier", "medium"
                v.quote = f.get("material_quote") or v.quote
                v.reasons.append(f"its official industry ({f['industry']}) is far from the theme's work and its own words name "
                                 f"{f.get('material') or 'what it supplies'}: a supplier, never counted")
            else:
                v.role, v.confidence = "unconfirmed", "low"
                v.reasons.append(f"its official industry ({f['industry']}) is far from the theme's work and no words of its own name "
                                 f"“{product}”: listed, in no figure, until its own words are read")
            return v
        # M2: a quote that names what its layer excludes is placed in the layer whose contract it meets, else not counted
        x = ctx.layer(v.layer)
        hit_ex = next((w for w in (x.excludes if x else []) if w and T.norm(w) in T.norm(v.quote)), None) if v.quote else None
        if hit_ex:
            other = next((y for y in ctx.layers if y.id != v.layer and y.role == "core"
                          and not any(w and T.norm(w) in T.norm(v.quote) for w in y.excludes) and _names_work(v.quote, ctx, y.id)), None)
            if other is not None:
                v.reasons.append(f"its quote names “{hit_ex}”, which “{x.name}” excludes: placed in “{other.name}”")
                v.layer = other.id
            else:
                v.confidence = "low"
                v.reasons.append(f"its quote names “{hit_ex}”, which its layer “{x.name}” excludes")
        if ev_seg and not any(k == "segment" for k, _t in v.evidence):
            v.evidence.append(("segment", f"{seg['name']}: {seg['pct']:g}% of revenue"))
        if ev_ind and not any(k == "industry_code" for k, _t in v.evidence):
            v.evidence.append(("industry_code", f["industry"]))
        if ev_list and not any(k == "index_list" for k, _t in v.evidence):
            v.evidence.append(("index_list", "named in a stored must-consider list"))
        if not (strong or ev_list):
            if v.quote and not ev_quote:
                v.reasons.append(f"its quote names neither “{product}” nor its layer's work")
            elif not v.quote:
                v.reasons.append(f"no sentence of its own words names “{product}”")
            v.confidence = "low"
            if not v.quote:
                v.role = "unconfirmed"
                if not c.segments and "no_segments" not in v.gaps:
                    v.gaps.append("no_segments")      # its words don't say: a segment of the product would
    # 6. supplier: an input maker the AI took for the theme's own
    # (harness184: never one of the theme's own official industry: Ludlow Jute's "rubber-bonded jute cloth" makes no jute maker a supplier)
    # gold190 (live Air conditioners: Vedanta, "exploration, production and sale of zinc, lead, silver, copper, aluminium ...", listed as a
    # conglomerate member of "Metals and mixed AC-related makers", a layer the map first named "Metal inputs for coils and tubes"): so is a
    # conglomerate (by its official industry) whose own words name an input and never the theme's product, and whose only words of its
    # layer's work are an input too ("copper"), though its industry is near a layer the map named for those inputs: it has no segment of
    # the theme's business to be counted by, only goods the theme's makers buy (a group whose words say its layer's own work, Grasim's
    # "viscose staple fibre" among man-made fibre makers, DCM Shriram's "chlor-alkali", stays the conglomerate member it is)
    input_only = bool(f.get("conglomerate")) and bool(MATERIALS.fullmatch(str(f.get("layer_work") or "").strip()))
    if v.role == "core" and (f.get("far") or input_only) and f.get("material") and not f.get("hit") and not f.get("industry_theme"):
        v.role, v.confidence = "supplier", "medium"
        v.reasons.append(f"its own words name {f['material']}, an input, and never “{product}”: a supplier, never counted")
        return v
    if v.role in COUNTED + ("adjacent",) and not f.get("mention"):          # harness184: a mention holds it in its map layer
        moved = layer_moved_why(c, ctx, v.quote)
        if moved and moved not in v.reasons:
            v.reasons.append(moved)
    # r1m (item 1): a company based abroad with no annual report at the SEC (theme_data.abroad_unfiled; one that files Form 20-F or 40-F is
    # counted like the others, the owner, December 2026, and roles.decision_of says where it is based), and a member of a layer the map marks adjacent, are adjacent participants: listed, never counted
    # rel225: one based abroad whose official industry and own words are another family's (Nippon Telegraph & Telephone listed among chip equipment
    # makers) is left out by rule 8 below, never listed as a participant of the theme
    of = f.get("other_family")
    if v.role in COUNTED and f.get("foreign_unfiled") and not (of and of.get("by") == "industry_words"):
        v.role = "adjacent"
        v.reasons.append(f"listed in the US but based abroad ({c.abroad}): an adjacent "
                         "participant, listed with its layer, in no total")
        return v
    x = ctx.layer(v.layer)
    ow = f.get("other_way") if v.role == "core" else None
    if ow and (x is None or x.role != "adjacent"):
        # 12. strict188: of the theme's official industry, but its own words say it earns another way and name none of the theme's work
        # (classify.other_way): its official industry alone never makes it core. An adjacent participant in the layer the map placed it in;
        # one the map placed in no layer of its own is left out as another business is (rule 8: a supplier when its words say it supplies)
        v.quote = ow["quote"] if T.quote_in(ow["quote"], c.about or "") else v.quote
        if f.get("map_placed") and f.get("mapped_layer"):
            v.role, v.confidence, v.layer = "adjacent", "medium", f["mapped_layer"]
            v.reasons.append(f"{ow['why']}: an adjacent participant in its map layer, listed with it, in no total")
        else:
            v.role, v.confidence, v.layer = ("supplier" if f.get("supplier_says") else "excluded"), "medium", None
            v.reasons.append(f"{ow['why']}, and the theme's map placed it in no layer of its own: left out of the theme's layers, in no figure")
        return v
    if v.role in COUNTED and x is not None and x.role == "adjacent":
        to = core_layer_for(c, ctx, x, v.quote) if strong_core(f, x, ctx) else None
        no_work = ctx.vetted.get(x.id) == NO_WORK
        if to is None and no_work and ow:
            # 12. strict188: in a layer of another way of earning, its official industry alone never moves it into a core layer
            v.reasons.append(ow["why"])
        elif to is None and no_work:
            to = industry_core(c, ctx, f)
        if to and no_work and also_theme_way(c, ctx):
            # 11. place187: the map reads it as earning mainly another way (its model), the theme's way only besides (its model's tags):
            # two businesses, the theme's one of them (Broadcom: semiconductors, and infrastructure software)
            v.layer, v.role = to[0], "conglomerate_segment"
            v.confidence = "medium" if v.quote else "low"
            if not c.segments and "no_segments" not in v.gaps:
                v.gaps.append("no_segments")
            v.reasons.append(f"its layer “{x.name}” is of businesses that earn another way than the theme's, and the theme's map reads it as "
                             f"earning mainly so (“{c.map_model}”), the theme's way only besides (“{', '.join(c.map_model_tags)}”): a "
                             "conglomerate's segment, " + to[1] + ", counted by that segment once its segments are stored")
            return v
        if to:
            # vet round 2: counted in the core layer its own words or its official industry say, never in the adjacent layer; one that no
            # core layer's work fits stays the adjacent participant its layer makes it (below)
            v.reasons.append(f"its layer “{x.name}” is adjacent to the theme, but its own words name “{f.get('hit')}” as its principal business"
                             if f.get("hit") else f"its layer “{x.name}” is of businesses that earn another way than the theme's, but its "
                             "official industry is the theme's own")
            v.layer = to[0]
            v.reasons.append(to[1])
        elif not c.segments and f.get("conglomerate"):
            # r3m: a conglomerate in an adjacent layer is listed as the conglomerate it is (its segment of that layer's business is the
            # part of it there), at low confidence: an adjacent layer's business enters no total, whole or by segment
            v.role, v.confidence = "conglomerate_segment", "low"
            if "no_segments" not in v.gaps:
                v.gaps.append("no_segments")
            v.reasons.append(f"a conglomerate ({f['conglomerate']}) in “{x.name}”, a layer adjacent to the theme: listed as one, by its "
                             "segment of that layer's business, in no total")
            return v
        elif no_work and f.get("other_family"):
            # place187: a layer of another way of earning lists only companies that are participants of the theme: one whose main business
            # is another family's (the rule 8 below applies to it as it did when its layer was counted) is left out
            v.role, v.confidence, v.layer = ("supplier" if f.get("supplier_says") else "excluded"), "medium", None
            v.reasons.append(f"its main business is not the theme's: {f['other_family']['why']}; left out of the theme's layers, in no figure")
            return v
        else:
            v.role = "adjacent"
            v.reasons.append((ctx.layer_why.get(x.id) or f"its layer “{x.name}” is adjacent to the theme")
                             + ": an adjacent participant, listed with its layer, in no total")
            return v
    # 7. the conglomerate rule
    if v.role == "core":
        seg, big = f.get("seg"), f.get("largest")
        if seg and seg.get("pct") is not None and seg["pct"] < SEGMENT_MAIN and big and big["name"] != seg["name"]:
            if seg["pct"] >= SEGMENT_MIN:
                v.role = "conglomerate_segment"
                v.reasons.append(f"its “{seg['name']}” segment is {seg['pct']:g}% of revenue (under {SEGMENT_MAIN:g}%): counted by that segment only")
            else:
                v.role = "adjacent"
                v.reasons.append(f"its “{seg['name']}” segment is only {seg['pct']:g}% of revenue: adjacent, never counted")
        elif not seg and big and big["pct"] >= SEGMENT_MAIN and f.get("hit") and not f.get("principal") \
                and not T.find_phrase(big["name"], ctx.phrases, 300):
            v.role = "adjacent"
            v.reasons.append(f"its principal segment is “{big['name']}” ({big['pct']:g}% of revenue) and it names “{f['hit']}” only as one "
                             "product among others")
        elif not c.segments and f.get("conglomerate"):
            # r1m (item 2): a conglomerate with no segments stored is listed as one, in its layer, never "unconfirmed" for lack of data:
            # counted by its segment of the theme's business once its segments are stored; until then in no revenue or value total
            quoted = bool(v.quote) or bool(f.get("hit") or f.get("layer_work")) or c.map_verified
            v.role, v.confidence = "conglomerate_segment", ("medium" if quoted else "low")
            if "no_segments" not in v.gaps:
                v.gaps.append("no_segments")
            v.reasons.append(f"a conglomerate ({f['conglomerate']}): counted by its segment of the theme's business once its segments are "
                             "stored; none is stored yet, so it is listed in its layer and in no revenue or market-value total")
    # 8. tel182: a company still counted whole whose main business is another lens family's (classify.other_family: its stated segment
    # revenue, else its official industry and its own words both) is not of the theme, whatever placed it (Telecom's map counted
    # transmission-tower, transformer and charger makers); an adjacent participant or a conglomerate's segment is already in no total
    # harness184: so is one its own words alone make adjacent (one item of a long list, one product among others), no segment revenue
    # stated: a company whose official industry and own words both say another, unrelated family's business is no participant of the theme
    # on a word of a list (Deepak Fertilisers' "fertlisers, agri services, bulk chemicals, mining chemicals and real estate" in Real estate);
    # one whose stated segments hold the theme's business as a line of its own stays the adjacent participant it is, and a member of a
    # layer the map marks adjacent was listed with its layer above
    of = f.get("other_family")
    if of and (v.role == "core" or (v.role == "adjacent" and of.get("by") == "industry_words")):
        # int198: a supplier a value-chain layer places (or an EPC contractor of the theme's plant) is an adjacent participant, listed
        # with its layer, in no total (classify.value_chain_supplier), when its own words name the theme's product or that layer's work;
        # a company whose words say it supplies others stays a supplier
        chain = None if f.get("supplier_says") else value_chain_supplier(c, ctx, v.layer)
        if chain and _names_work(T.own_words(c.about or ""), ctx, v.layer):      # its own words name that work: a placement, not a slip
            v.role, v.confidence = "adjacent", "medium"
            v.reasons.append(f"its main business is not the theme's ({of['why']}), but {chain}: an adjacent participant, listed with its "
                             "layer, in no total")
            return v
        v.role, v.confidence, v.layer = ("supplier" if f.get("supplier_says") else "excluded"), "medium", None
        v.reasons.append(f"its main business is not the theme's: {of['why']}; left out of the theme's layers, in no figure")
        return v
    # 10. place187: another regulated lender (a bank in a non-bank lenders' theme) is never counted, whatever placed it: an adjacent
    # participant, listed with its layer, in no total
    rg = f.get("other_regulated")
    if rg and v.role in COUNTED:
        v.role, v.confidence = "adjacent", "medium"
        v.reasons.append(f"its official industry (“{rg['industry']}”) is of another regulated lender than the theme's ({rg['family']}): an "
                         "adjacent participant, listed with its layer, in no total")
    return v


def industry_core(c: Cand, ctx: Ctx, f: dict) -> tuple[str, str] | None:
    """place187: (core layer id, why) for a company of the theme's own official industry, that industry of the family the theme's name says
    (ctx.home's first), in a layer of another way of earning (vet.NO_WORK): the core layer most of the map's companies of its industry are
    in; None else (Software's NerdWallet, filed as "Computer Processing & Data Preparation", an IT services industry, stays the adjacent
    participant its layer makes it)."""
    if not f.get("industry_theme") or not c.industry or not ctx.home:
        return None
    from ...company_engine import family as FA
    ind = FA.by_industry(c.industry)
    if not ind or ind[0] != ctx.home[0]:
        return None
    lid = ctx.industry_layer.get(T.norm(c.industry[-1]))
    y = ctx.layer(lid) if lid else None
    if y is None or y.role != "core":
        return None
    return y.id, f"counted in “{y.name}”, where the map puts most companies of its official industry (“{c.industry[-1]}”)"


def also_theme_way(c: Cand, ctx: Ctx) -> bool:
    """place187: whether the theme's map reads the company as earning the theme's own way only besides its main way (a tag of its model)."""
    from ...intel import theme_check as TC
    home = ctx.home_earns
    return bool(home) and TC.model_family(c.map_model) != home and any(TC.model_family(t) == home for t in c.map_model_tags or [])


# ---------- the second pass ----------
ADVERSARIAL_SYSTEM = """You check another analyst's placement of listed companies in a stock-market theme. Be sceptical: for each company,
from its own words only, say whether the verdict is right. When it is wrong, give the right role ("core", "adjacent", "supplier",
"customer", "conglomerate_segment", "excluded" or "unconfirmed"), the layer id and the sentence of its own words, copied exactly, that
shows it.
Reply with ONLY this JSON: {"checks": [{"symbol": "", "agree": true, "role": "", "layer": "", "quote": "", "why": ""}]}"""


def to_challenge(verdicts: dict[str, Verdict], cands: dict[str, Cand], feats: dict[str, dict], most: int = ADVERSARIAL_TOP) -> list[str]:
    """The verdicts the second pass checks: the `most` largest counted companies by revenue, and every verdict that conflicts with the
    company's industry (counted with an industry far from the theme's; left out while of the theme's own industry)."""
    counted = [s for s, v in verdicts.items() if v.role in COUNTED and v.confidence in ("high", "medium")]
    counted.sort(key=lambda s: (-(cands[s].revenue or 0), s))
    out = counted[:most]
    for s, v in sorted(verdicts.items()):
        f = feats.get(s) or {}
        conflict = (v.role in COUNTED and f.get("far")) or (v.role in ("excluded", "supplier", "customer") and f.get("industry_theme"))
        if conflict and s not in out:
            out.append(s)
    return out


def adversarial(verdicts: dict[str, Verdict], cands: dict[str, Cand], feats: dict[str, dict], ctx: Ctx) -> dict[str, Verdict]:
    """The verdicts after the second pass (see the module's note): at most two calls of ADVERSARIAL_TOP companies each."""
    picks = to_challenge(verdicts, cands, feats)
    if not picks or ctx.asker is None:
        return verdicts
    out = dict(verdicts)
    layer_lines = [{"id": x.id, "name": x.name, "definition": x.definition, "excludes": x.excludes} for x in ctx.layers]
    for i in range(0, min(len(picks), 2 * ADVERSARIAL_TOP), ADVERSARIAL_TOP):
        batch = picks[i:i + ADVERSARIAL_TOP]
        lines = [{"symbol": s, "name": cands[s].name, "industry": " > ".join(cands[s].industry), "words": str(cands[s].about or "")[:700],
                  "verdict": {"role": verdicts[s].role, "layer": verdicts[s].layer, "quote": verdicts[s].quote}} for s in batch]
        raw = ctx.asker("adversarial", ADVERSARIAL_SYSTEM, f"THEME: {ctx.theme}\nLAYERS: {json.dumps(layer_lines, ensure_ascii=False)}\n"
                                                         f"COMPANIES: {json.dumps(lines, ensure_ascii=False)}")
        for ch in (raw.get("checks") if isinstance(raw, dict) else None) or []:
            s = str((ch or {}).get("symbol") or "").upper() if isinstance(ch, dict) else ""
            if s not in batch or ch.get("agree") is not False:
                continue
            v = Verdict.from_json(out[s].to_json())
            q = str(ch.get("quote") or "").strip()
            why = str(ch.get("why") or "").strip()[:200]
            role = ch.get("role")
            if role in ("core", "adjacent", "supplier", "customer", "conglomerate_segment", "excluded", "unconfirmed") and q \
                    and T.quote_in(q, cands[s].about or ""):
                v.role, v.quote, v.confidence = role, q, "medium"
                lid = ch.get("layer")
                v.layer = lid if ctx.layer(lid) else (best_layer(cands[s], ctx, q) if role in COUNTED + ("adjacent",) else None)
                v.reasons.append("the second pass's verdict, on its own words" + (f": {why}" if why else ""))
            else:
                v.confidence = "low"
                v.reasons.append("disputed by the second pass" + (f": {why}" if why else "") + "; listed under review, never counted")
            out[s] = v
    return out
