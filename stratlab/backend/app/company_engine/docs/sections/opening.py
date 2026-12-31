"""F: the company deck's opening pages (company plan section 4): 0 the cover, 1 what the filings show, 2 the business and how it earns."""
from __future__ import annotations

import re

from ....data_rules import OTHER_INCOME
from ....theme_engine.docs import spec as S
from ...gates.advice import banned_in
from ...narrative import findings as FI
from ...narrative import headlines as H
from .. import drawn as DR
from .. import refs as R
from .base import DISCLAIMER, ai_use, Ctx, card_cols, cell, cell_words, dated, on_first_page, quoted, raw, section, series, text, tile, top_line, usable, year_table, years_behind

BASIS_LABEL = {"pe": ("P/E", "earnings"), "pb": ("P/B", "book value"), "ev_ebitda": ("EV/EBITDA", "EBITDA"), "p_ev": ("P/EV", "embedded value")}


def basis(ctx: Ctx) -> str:
    """The valuation multiple the family is read on (its lens "company" block; P/B for lenders), falling back to P/E when the model has
    no value of it."""
    b = ctx.model.lens.valuation_basis or ("pb" if ctx.lender or ctx.insurer else "pe")
    if ctx.lender and b == "pe":
        b = "pb"
    for x in (b, "pe", "pb"):
        if usable(ctx, f"co:{ctx.sym}:{x}"):
            return x
    return b


_IT_IS = re.compile(r"^It(?=\s+(?:is (?:primarily|mainly|engaged|an?|the|one)|designs|makes|manufactures|offers|provides|produces|operates|owns|deals|sells)\b)")
_NO_BUSINESS = re.compile(r"\b(?:graduated|(?:son|brother|father|sister|daughter)-in-law|University|Bachelor|is an? (?:[A-Z]\w+ )?public limited (?:liability )?company|was originally incorporated as)\b")
_LEANS_TOO = re.compile(r"^(?:However|Collectively|Apart from (?:this|that)|As (?:such|a result)|For example|Similarly|Therefore|Accordingly|Consequently)\b")
_LISTED = re.compile(r"(?<![\w(])(?:[ivx]+|[a-z]|\d)\)")          # "i) millimeter wavelength ...": a list's mark, no bracket


def _says(x: str, first: bool) -> bool:
    """Whether a sentence stands on the page by itself: its brackets whole, four words or more, of the business and not of a person or the company's legal
    form, and the first one leaning on none before it (ov r1, the captured companies: "Department of Defense) providing a ...", "Government and allies.",
    "Yosef Eichorn graduated from ...", "This segment develops ...", "In addition, a new plant is ...")."""
    from ....theme_engine.narrative.blurbs import _LEANS
    depth = 0
    for c in _LISTED.sub("", x):
        depth += (c == "(") - (c == ")")
        if depth < 0:
            return False
    return depth == 0 and len(x.split()) >= 4 and not _NO_BUSINESS.search(x) and not (first and (_LEANS_TOO.match(x) or _LEANS.match(x) and not _IT_IS.match(x)))


_THE_COMPANY = re.compile(r"^(?:The )?[Cc]ompany(?=['’\s])")


def said_already(x: str, kept: str) -> bool:
    """ov r1 (Choksi Laboratories: "... provides contract testing and analytical services. The company provides contract testing and analytical services."):
    whether a sentence has no word of its own beside those before it."""
    words = lambda t: {w[:5] for w in re.findall(r"[a-z]{4,}", t.lower())} - {"compa", "busin", "engag", "provi", "manuf", "produ", "invol", "opera", "that", "with", "which"}          # noqa: E731
    return bool(kept) and words(x) <= words(kept)


def _about(ctx: Ctx) -> str:
    """The company's own one-line description (the business read's summary), when it carries no figure (N1) and none of the words the
    advice line bans (S1: AI's words are ours)."""
    from ....theme_engine.narrative.text import figures_in
    from ....theme_engine.narrative.blurbs import by_its_letters, by_name, garbled, headless, lines_of, named, not_business, of_another_subject, of_its_group, stopped, tidy, under_which_name, unheaded
    from .base import sentences
    s, name = ctx.model.business.summary, H.short_name(ctx.model, ctx.sym)
    m_name = ctx.model.header.name or name
    t = by_its_letters(tidy(unheaded(" ".join(((s.text if s else "") or "").split()))), m_name, ctx.sym)
    t = under_which_name(t, m_name, ctx.model.header.region == "IN")
    if t.startswith("From its own filings:"):          # ov r1: a list of its notices' titles says nothing of what it does (blurbs.candidates' rule)
        return ""
    from .... import what_it_does as W
    region = ctx.model.header.region
    says = lambda x, first: not stopped(x, m_name) and not not_business(_THE_COMPANY.sub(name, x), name) and _says(x, first) and not (          # noqa: E731
        first and region != "IN" and of_another_subject(x, m_name, ctx.sym))          # (an Indian company's text is written of the company)
    # gold196 (the recaptured MSFT, 19 Dec: "... Fiscal 2026 revenue was $331.8 billion, up 18%." after two sentences of what it does, and
    # the whole description was dropped from the cover and the business page): its leading sentences that carry no figure are kept
    kept, read, theirs = "", "", False
    for x in sentences(t):
        said_of = headless(x, m_name)          # (and what follows a line on the group is of the group until the company is named again)
        theirs = of_its_group(said_of, read, m_name) or theirs and not said_of.lower().startswith((name.split()[0].lower() + " ", "the company", "company "))
        read += x + " "
        if theirs:
            continue
        if figures_in(x) or banned_in(x):
            break
        x = headless(x, m_name)                  # ov r1 (UltraTech: "... across globe. Market Position: UltraTech Cement, is the world's largest ...")
        if not says(x, not kept) or said_already(x, kept):          # ov252 (Bradesco: "We are a sociedade anônima organized under the laws of Brazil."): true, and nothing it does
            continue
        said = _IT_IS.sub(name, x) if not kept and _IT_IS.match(x) else by_name(x, m_name)
        kept += said if kept or not said else named(said, m_name) + " "          # ov r1 (Kimco: "The Company is the leading owner of ..." on its cover): first by its name
    if max([W.worth(x) for x in sentences(kept)] or [0]) <= 0:
        # ov r1: nothing kept says its work (what_it_does.worth, the one measure of it on every page): the sentence that does, wherever it stands
        later = [x for x in map(lambda x: headless(x, m_name), sentences(t)) if W.worth(x) >= W.ENOUGH and not figures_in(x) and not banned_in(x) and says(x, True)]
        for x in sorted([x for x in later if " never " not in x], key=W.worth, reverse=True):
            one = named(_IT_IS.sub(name, by_name(x, m_name)), m_name).strip()
            if one.lower().startswith(name.split()[0].lower()) and not garbled(one) and len(one) <= 300:          # (of the company by its name: "The manufacturing unit is in Bengaluru.")
                kept = one
                break
        if not kept.strip():          # ov r1 (Kyndryl: "a leading provider of ... in more than 60 countries", and no line at all where the theme deck had one): the themes' own reading of the text
            kept = next((x for x in lines_of(t, m_name, None, 240) if W.worth(x) >= W.ENOUGH and not figures_in(x) and not banned_in(x) and says(x, True)), "")
    t = next((c for n in (300, 240, 180) if (c := _clauses(kept.strip(), n))), "") if kept.strip() else ""
    return "" if not t or figures_in(t) or banned_in(t) else t


def _theme_line(ctx: Ctx) -> list[dict]:
    links = [t for t in ctx.model.themes if t.name]
    if not links:
        return []
    t = next((x for x in links if x.counted), links[0])
    words = f"Part of the {t.name} theme" + (f", in its {t.layer_name} part" if t.layer_name else "") + "."
    return [{"text": words, **({"url": t.url} if t.url else {})}]


def unbroken(ctx: Ctx, prefix: str) -> list[float]:
    """A ratio's years up to the latest, back to the first one with no meaning (debt to a net worth that was below nil), three or more."""
    out: list[float] = []
    for y in reversed(ctx.years):
        if not usable(ctx, f"{prefix}@{y}"):
            break
        out.insert(0, raw(ctx, f"{prefix}@{y}"))
    return out if len(out) >= 3 else []


def cover(ctx: Ctx):
    m, sym = ctx.model, ctx.sym
    b = basis(ctx)
    lab, _ = BASIS_LABEL.get(b, ("P/E", "earnings"))
    ret = "roe" if ctx.lender or ctx.insurer else "roce"
    growth = next((r for r in ("sales_cagr_5y", "sales_cagr_3y", "sales_cagr_10y") if usable(ctx, f"co:{sym}:{r}")), "sales_cagr_5y")
    gwords = {"sales_cagr_5y": "a year over five years", "sales_cagr_3y": "a year over three years", "sales_cagr_10y": "a year over ten years"}
    tiles = [
        tile(ctx, f"co:{sym}:cap", "Market value", dated(ctx)),
        tile(ctx, f"co:{sym}:{b}", lab, dated(ctx)),
        tile(ctx, f"co:{sym}:{ret}", "Return on equity" if ret == "roe" else "Return on capital employed",
             [{"text": f"in the year to {ctx.Y}"}] if ctx.Y else [], series(ctx, f"rs:{ret}", ctx.years)),
        tile(ctx, f"co:{sym}:{growth}", "Revenue growth" if ctx.lender or ctx.insurer else "Sales growth", [{"text": gwords[growth]}],
             series(ctx, "st:sales", years_behind(ctx, growth))),
        None if ctx.lender or ctx.insurer else tile(ctx, f"co:{sym}:debt_equity", "Debt to equity",
                                                    [{"text": f"at the end of {ctx.Y}"}] if ctx.Y else [], unbroken(ctx, "rs:debt_equity")),      # ov r1: a balance is of a day
    ]
    tiles = [t for t in tiles if t]
    if len(tiles) < 3 and ctx.Y:  # ov252 (Wheeler REIT: a market value held and nothing else priced, so no cover and no deck; EPR: one tile across the
        said = [{"text": f"in the year to {ctx.Y}"}]     # whole page): what the year's filing says is beside the few there are
        tiles += [t for t in (tile(ctx, f"st:sales@{ctx.Y}", top_line(ctx, "Sales"), said), tile(ctx, f"st:profit@{ctx.Y}", "Net profit", said) or
                              (None if ctx.lender or ctx.insurer else tile(ctx, f"st:ebitda@{ctx.Y}", "EBITDA", said)),
                              tile(ctx, f"rs:net_margin@{ctx.Y}", "Net margin", said)) if t]
    if not tiles:
        ctx.omit("cover", "the model has no figure for the cover")
        return None
    caption = "Each tile is one figure of the company" + ("; the line under a tile is the same figure over the years" if any(
        len(t["series"]) >= 2 for t in tiles) else "") + "."
    lead = S.visual("kpi_tiles", "cover_tiles", f"{H.short_name(m, sym)} in figures", {"tiles": tiles}, caption, min_h=2.4)
    about = _about(ctx)
    # gold196 (the recaptured SUNPHARMA and VOLTAS, 19 Dec: a three-line description beside the rating letters' AI line made the table
    # 2.70 in where the cover has 2.66, and the whole table went to the appendix, the cover 49% full): the description is said in its
    # whole clauses that keep the table on the cover (`base.on_first_page`), else none; the business page prints it whole. When even that does not
    # keep it on the cover, it is drawn as it was
    first = None
    for words in _shorter(about):
        sec = section("cover", "cover", m.header.name, H.cover(m, sym, ctx.Y), [lead, _about_table(ctx, words)])
        first = first or sec
        if on_first_page(sec):
            return sec
    return first


# a list's item: a few words in small letters with no "and", no verb first ("makes ...") and no aside's opening ("a Delaware corporation", "with ...", "based in ...")
_ITEM_OF_A_LIST = re.compile(r"(?!(?:an?|the|its|our|with|which|that|who|where|when|while|including|through|such|based|together|as|by|for|from|in|on|of|to|at|under|primarily|mainly|"
                             r"particularly|especially|also|both|one|founded|headquartered|incorporated|established|formerly|along|via|using|serving|offering|providing|making|"
                             r"focus\w+|operat\w+)\b)(?![a-z]+(?:es|[^s]s)\s+[a-z]+\s)(?!.*\b(?:and|or|is|are|was|were|has|have)\b)[a-z][\w-]*(?: [\w-]+){0,4}\.?")


def _clauses(about: str, n: int) -> str:
    """The description's whole clauses within `n` characters, ending as a sentence does; "" where the cut falls inside a list."""
    from ....theme_engine.narrative.text import whole_clause
    t = whole_clause(about, n)
    rest = about[len(t):] if about.startswith(t) else ""
    if rest.startswith(",") and ", " in t.rsplit(". ", 1)[-1] and re.match(r"[^.]*, and ", rest):
        return ""             # ov r1 (Voltas: "... other cooling products, home appliances through its Voltbek venture."): with no "and" for its last
    last = t.rsplit(". ", 1)[-1]
    if rest.strip(" .") and ", " in last and _ITEM_OF_A_LIST.fullmatch(last.rsplit(", ", 1)[-1]) and re.match(r"[^.]*,[^.]* and ", rest):
        # (Voltas again: "sells air conditioners and other cooling products, home appliances."): a list cut before its last ends at the item that has its "and"
        a = t.rsplit(", ", 1)[0]
        if re.search(r"[a-z][\w-]* and (?:[\w-]+ ){0,3}[\w-]+[^s\W]s$", a):          # (its last a thing in the plural: "long-term, net leases" stays whole)
            return a + "."
    # ov r1 (Fifth Third: "... of 1956, as amended" on the cover's page): a clause that stands as the sentence ends as one
    return t + "." if t and about.endswith(".") and t[-1] not in ".!?…" else t


def _shorter(about: str) -> list[str]:
    """The description, then its shorter whole-clause cuts (each shorter than the one before), then none."""
    out = [about] if about else []
    for n in (200, 160, 120, 90, 60):
        t = _clauses(about, n) if about else ""
        if not t:
            continue
        if len(t) < len(out[-1]) and not t.endswith("…"):
            out.append(t)
    return out + [""]


def _about_table(ctx: Ctx, about: str):
    from .lens import family_word, in_family
    lines = []
    if about:
        lines.append(S.row("about", {"what": text("What it does"), "text": text(about, ai=True)}))
    # cfix192: the family and the theme are said in one row ("Read as"), so the table keeps a row's height in hand beside the tiles. Live
    # ULTRACEMCO and HDFCBANK (a rating letter read, so a three-line AI row, and a two-line description) needed 2.80 in where the cover
    # has 2.66; the whole table, the disclaimer and the AI line with it, went to the appendix and left the cover half empty.
    fam = family_word(ctx.family, ctx.model.header.region) if ctx.family else ""
    read_as = [{"text": f"A company of the {in_family(fam)} family: its pages and measures are that family's."}] if fam else []
    if ctx.holding:
        read_as = [{"text": "A holding company: read on its book value and the return on it, and on what it owns."}]
    if tl := _theme_line(ctx):
        read_as += [{"text": " "}, tl[0]] if read_as else [tl[0]]
    if read_as:
        lines.append(S.row("family", {"what": text("Read as"), "text": read_as}))
    dates = []
    for ref, words in (("header:prices_as_of", "Prices as of "), ("header:figures_as_of", "figures to " if usable(ctx, "header:prices_as_of") else "Figures to "),
                       ("header:latest_filing_at", "latest filing read "), ("header:next_results", "next results due ")):
        if usable(ctx, ref):
            dates += [{"text": ("; " if dates else "") + words}, cell(ctx, ref)]
    if dates:
        lines.append(S.row("dates", {"what": text("Dates"), "text": dates}))
    lines.append(S.row("disclaimer", {"what": text("Please note"), "text": text(DISCLAIMER)}))
    lines.append(S.row("ai", {"what": text("AI"), "text": text(ai_use(ctx.model))}))
    return S.table("about", "About this deck", [S.col("what", "About"), S.col("text", "What it says")], lines, priority=2)


SCORE_COLS = [("sales_cagr_5y", "Sales growth, five years", "higher"), ("ebitda_margin", "EBITDA margin", "higher"),
              ("net_margin", "Net margin", "higher"), ("roce", "ROCE", "higher"), ("roe", "ROE", "higher"),
              ("debt_equity", "Debt to equity", "lower")]
LENDER_SKIP = {"ebitda_margin", "roce", "debt_equity"}            # rows.NOT_FOR_LENDERS: no lender is read on them (K7)
SCORE_MIN = 3


def findings(ctx: Ctx):
    m, sym = ctx.model, ctx.sym
    items = FI.items(m, ctx.lender or ctx.insurer)
    cols = [(k, top_line(ctx, lab), b) for k, lab, b in SCORE_COLS if not ((ctx.lender or ctx.insurer) and k in LENDER_SKIP)
            and usable(ctx, f"co:{sym}:{k}") and usable(ctx, f"co:peers:{k}")]
    blocks = []
    if len(cols) >= SCORE_MIN:
        rows = [{"key": sym, "name": H.short_name(m, sym), "cells": {k: cell(ctx, f"co:{sym}:{k}") for k, _l, _b in cols}},
                {"key": "peers", "name": "Peer median", "cells": {k: cell(ctx, f"co:peers:{k}") for k, _l, _b in cols}}]
        blocks.append(S.visual("scorecard", "scorecard", f"{H.short_name(m, sym)} beside the median of its peers",
                               {"rows": rows, "cols": [{"id": k, "label": lab, "better": b} for k, lab, b in cols]},
                               "A column a measure, the company's own figure above its peers' median (the peers are named on the peers "
                               "page); the shading only orders the two cells of a column.", min_h=1.6))
    if not blocks and len(items) == 1:         # ov r1 (K G Denim: one margin as the page's title, as its only card and as the next page's title): a page is two findings or more
        ctx.omit("findings", "only one finding is stored, and the page it belongs to says it")
        return None
    if items:
        blocks.append(S.visual("icons", "findings", "What the filings show", {"items": [{"key": i["key"], "badge": "", "text": i["text"]}
                                                                                        for i in items],
                                                                     # one to a row only when the list is alone on its page
                                                                     "cols": 2 if blocks else card_cols(len(items)),
                                                                     # ui197: beside the scorecard the findings are a list led by their
                                                                     # figures; alone, cards each with its figure large
                                                                     **({"beside": True} if blocks else {})},
                               "Each line is a filed figure; the peers' median is beside it where three or more peers have it.",
                               priority=2, min_h=2.0))
        if len(blocks) == 1:                      # rel247: no peers' medians to shade: each finding with its own picture
            blocks = DR.lead(DR.findings(ctx, items), blocks)
    if not blocks:
        ctx.omit("findings", "too few figures are stored to work a finding out from")
        return None
    return section("findings", "findings", "What the filings show", H.findings_title(m, sym) if len(cols) >= SCORE_MIN else
                   (items[0]["text"] if items else None), blocks)


FROM_EBITDA = [("ebitda", "EBITDA", "total", 1), ("other_income", OTHER_INCOME, "delta", 1), ("dep", "Depreciation", "delta", -1),
               ("interest", "Interest", "delta", -1), ("pbt", "Profit before tax", "total", 1)]


def _steps(ctx: Ctx, order: list | None = None) -> list[dict]:
    Y = ctx.Y
    order = order or ([("sales", "Revenue", "total", 1), ("interest", "Interest paid", "delta", -1), ("expenses", "Operating costs", "delta", -1),
              ("other_income", "Other income", "delta", 1), ("dep", "Depreciation", "delta", -1), ("pbt", "Profit before tax", "total", 1)]
             if ctx.lender or ctx.insurer else
             [("sales", "Sales", "total", 1), ("expenses", "Operating costs", "delta", -1), ("other_income", OTHER_INCOME, "delta", 1),
              ("dep", "Depreciation", "delta", -1), ("interest", "Interest", "delta", -1), ("pbt", "Profit before tax", "total", 1)])
    out = []
    for line, name, kind, sign in order:
        ref = f"st:{line}@{Y}"
        if not usable(ctx, ref):
            if kind == "total":
                return []
            continue
        v = raw(ctx, ref)
        if kind == "delta" and sign < 0 and v < 0:          # ov r1 (Power Integrations: a green step up marked "−$12 m"): what the lines after it added is a gain, by its size
            name, ref = f"{name}, a net gain", ref + R.SIZE
        out.append({"name": name, "kind": kind, "value": sign * v if kind == "delta" else v, "cell": cell(ctx, ref)})
    return out


def _bars(steps: list[dict]) -> list[dict]:
    """The steps drawn: ov252, a line filed as nil is no step (an insurer's "Interest paid" drew an empty one), as it is no bar in _year_bars."""
    return [s for s in steps if s["kind"] == "total" or s["value"]]


US_STEPS = [("sales", "Sales", "total", 1), ("expenses", "Operating costs", "delta", -1), ("ebitda", "EBITDA", "total", 1),
            ("dep", "Depreciation", "delta", -1), ("after_ebitda", "Interest, tax and other items", "delta", -1), ("profit", "Net profit", "total", 1)]


def _us_steps(ctx: Ctx) -> list[dict]:
    """us211: a US company's account from sales to net profit (figures/us_account), when every line is there and each total is the running
    sum before it; [] else."""
    from ....theme_engine.viz.waterfall import TOL
    if ctx.model.header.region != "US" or ctx.lender or ctx.insurer:
        return []
    got = _steps(ctx, US_STEPS)
    if len(got) != len(US_STEPS):
        return []
    run = got[0]["value"]
    for s in got[1:]:
        if s["kind"] == "delta":
            run += s["value"]
        elif abs(run - s["value"]) > TOL:
            return []
    return got


def reconciles(steps: list[dict]) -> bool:
    """Whether the filed steps add up to profit before tax as filed (the waterfall's own tolerance): a waterfall is drawn only then, so it
    never prints a sum of its own. (The step from profit before tax to net profit is tax, which the statements file as a rate only: the
    waterfall ends at profit before tax.)"""
    from ....theme_engine.viz.waterfall import TOL
    if len(steps) < 3:
        return False
    run = steps[0]["value"]
    for s in steps[1:-1]:
        run += s["value"]
    return abs(run - steps[-1]["value"]) <= TOL


# ov r1 (RACL Geartech: interest first, and no operating profit at all): the lines in the order the bridge takes them, a lender's interest right after its revenue; the
# operating profit stands where the operating costs are not stored
PL_BARS = [("sales", "Sales"), ("expenses", "Operating costs"), ("ebitda", "EBITDA"), ("other_income", OTHER_INCOME), ("dep", "Depreciation"),
           ("interest", "Interest"), ("pbt", "Profit before tax"), ("profit", "Net profit")]


def _year_bars(ctx: Ctx):
    """The year's account line by line, each as filed (when the filed lines do not add up to profit before tax, so no waterfall)."""
    Y = ctx.Y
    names = dict(PL_BARS)
    if ctx.lender or ctx.insurer:
        names.update(sales="Revenue", interest="Interest paid", other_income="Other income")
    # deep206deck: a line filed as nil is no bar (an insurer's "Interest paid ₹0.0 cr" drew an empty row)
    # ov r1 (Easy Trip Planners: sales, depreciation and interest under "the loss before tax was ₹52 cr"): a loss is a bar too, left of the line
    keys = [k for k, _n in PL_BARS if usable(ctx, f"pl:{Y}@{k}") and ((v := raw(ctx, f"pl:{Y}@{k}") or 0) > 0 or v < 0 and k in ("ebitda", "other_income", "pbt", "profit"))]
    if "expenses" in keys or ctx.lender or ctx.insurer:
        keys = [k for k in keys if k != "ebitda"]
    if ctx.lender or ctx.insurer:
        keys.sort(key=lambda k: {"sales": 0, "interest": 1}.get(k, 2))
    items = [{"name": names[k], "value": raw(ctx, f"pl:{Y}@{k}"), "cell": cell(ctx, f"pl:{Y}@{k}")} for k in keys]
    if len(items) < 3:
        return None
    return S.visual("share_bars", "year_lines", f"The year to {Y}, line by line", {"items": items, "keep_order": True, "top_n": len(items)},
                    "A bar a line of the year's profit and loss account, as filed, in the order the account runs.", min_h=2.8)


AFTER_TAX = 0.1          # of the net profit: from here the stated tax rate does not explain the step from profit before tax to net profit


def _after_tax(ctx: Ctx) -> list[dict]:
    """ov r1 (Minda Corporation: ₹384 cr before tax, a tax rate of 28% and ₹358 cr of net profit; DLF: ₹2,932 cr, 11% and ₹4,415 cr): a net profit the stated
    tax rate does not lead to says so beside the lines."""
    Y = ctx.Y
    pbt, tax, net = f"st:pbt@{Y}", f"rs:effective_tax@{Y}", f"st:profit@{Y}"
    if not all(usable(ctx, r) for r in (pbt, tax, net)):
        return []
    left, got = raw(ctx, pbt) * (1 - raw(ctx, tax) / 100), raw(ctx, net)
    if abs(got - left) <= AFTER_TAX * abs(got) or abs(got - left) <= raw(ctx, pbt) * 0.02 + 2:          # (the rate is stated in whole points, the amounts in whole crores)
        if raw(ctx, pbt) > 0 > raw(ctx, tax) and got > raw(ctx, pbt) * 1.02:          # (Suzlon Energy: ₹2,422 cr before tax and ₹3,163 cr after it, and no word on why)
            return [{"text": "Tax was a credit in the year, at a stated rate of "}, cell(ctx, tax), {"text": ": that is why net profit of "}, cell(ctx, net),
                    {"text": " is above profit before tax of "}, cell(ctx, pbt), {"text": "."}]
        return []
    more = got > left
    return [{"text": "Net profit of "}, cell(ctx, net), {"text": f" is {'more' if more else 'less'} than profit before tax of "}, cell(ctx, pbt),
            {"text": " less tax at the stated "}, cell(ctx, tax),
            {"text": ": it holds " + ("something added" if more else "something taken off") + " after tax that the stored lines do not name, such as "
             + ("a share of the profit of companies it owns part of." if more else "a business it has closed or a share of another company's loss.")}]


def _coins(ctx: Ctx):
    """deck241 (the owner, 25 Dec: the approved deck pictures): the year's sales as a hundred coins, coloured by where they went, with what
    the middle one of its peers keeps. The deck's own picture, on a page of its own; the account's bridge stands on the page behind it.
    None when the year has no such split (docs/per100: a loss, lines that do not add up)."""
    from ....theme_engine.narrative.text import number_word
    from .. import per100
    m, sym, Y = ctx.model, ctx.sym, ctx.Y
    split = per100.parts(m, Y)
    if not split:
        return None
    fin = ctx.lender or ctx.insurer
    sign, coin = R.coin(m)
    took = "of revenue it earned" if fin else "it billed"
    meta = {"parts": [{"key": p["key"], "name": p["name"], "value": p["value"], "cell": cell(ctx, f"per100:{p['key']}@{Y}")} for p in split],
            "sign": sign, "deck_only": True,
            "sub": [{"text": f"Each coin stands for one {coin} in a hundred of the "}, cell(ctx, f"st:sales@{Y}"), {"text": f" {took} in the year to {Y}."}],
            "kept": [cell(ctx, f"st:profit@{Y}"), {"text": " of net profit in the year"}]}
    out = R.out_of_median(m, "net_margin")               # the peers named are the ones the median is of
    own = [p for p in m.peers.members if usable(ctx, f"co:{p.symbol}:net_margin") and p.symbol not in out]
    # ov252: "keeps" asks for something kept: a middle peer that keeps nothing, or loses money, is on the peers page, and has no words here
    if m.peers.enough and usable(ctx, "per100:peers") and len(own) >= 3 and (R.value(m, "per100:peers") or 0) >= 0.005:
        meta["peer"] = [{"text": ("The middle one" if len(own) % 2 else "The middle") + " of its peers keeps "}, cell(ctx, "per100:peers")]
        names = own if len(own) <= 8 else own[:6]
        said: list[dict] = [{"text": f"The {number_word(len(own))} peers: " if len(own) <= 12 else "Among its peers: "}]
        for i, p in enumerate(names):
            said += [{"text": " and " if i == len(names) - 1 and len(names) == len(own) else ", "}] if i else []
            said.append({"text": H.short_name(m, p.symbol), "name": p.symbol})
        if len(names) < len(own):
            said.append({"text": f" and {number_word(len(own) - len(names))} more" if len(own) - len(names) <= 12 else " and others"})
        meta["peers"] = said + [{"text": "."}]
    return S.visual("coins", "coins", "", meta, f"A hundred coins, one for each {coin} in a hundred of the year's {'revenue' if fin else 'sales'}: "
                    "the colours say where each went, in the order of the list beside them.", min_h=4.4)


def business(ctx: Ctx):
    m, sym, Y = ctx.model, ctx.sym, ctx.Y
    steps = _steps(ctx)
    ebitda = [] if ctx.lender or ctx.insurer else _steps(ctx, FROM_EBITDA)
    if reconciles(steps):
        lead = S.visual("waterfall", "where_sales_went", f"Where the {top_line(ctx, 'sales')} of the year to {Y} went", {"steps": _bars(steps), "unit": ""},
                        top_line(ctx, "Sales on the left; each cost drawn down and other income up, to the profit before tax left."), min_h=2.8)
    elif us := _us_steps(ctx):             # us211: a US account, its costs line and what lies between EBITDA and net profit worked out
        lead = S.visual("waterfall", "where_sales_went", f"Where the sales of the year to {Y} went", {"steps": _bars(us), "unit": ""},
                        "Sales on the left; operating costs drawn down to EBITDA, then depreciation, interest, tax and other items to the net "
                        "profit left.", min_h=2.8)
    elif reconciles(ebitda):               # the costs line is not stored: from the operating profit (EBITDA) as filed
        lead = S.visual("waterfall", "where_sales_went", f"From operating profit to profit before tax, the year to {Y}",
                        {"steps": _bars(ebitda), "unit": ""}, "Operating profit (EBITDA) on the left; other income drawn up and depreciation and "
                                                       "interest down, to the profit before tax left.", min_h=2.8)
    else:
        lead = _year_bars(ctx)
    if lead is None:
        ctx.omit("business", "too few lines of the latest year's account are stored to draw it")
        return None
    blocks = [lead]
    if after := _after_tax(ctx):
        blocks.append(S.words("after_tax", after, priority=2))
    biz = m.business
    rows = []
    if about := _about(ctx):
        rows.append(S.row("summary", {"what": text("What it does"), "text": text(about, ai=True)}))
    for i, c in enumerate(biz.customers[:4]):
        from ....theme_engine.narrative.text import figures_in
        if c.text and not figures_in(c.text) and not banned_in(c.text):
            rows.append(S.row(f"customer:{i}", {"what": text("Customers"), "text": text(c.text, ai=True)}))
    for i, d in enumerate(biz.drivers[:4]):
        from ....theme_engine.narrative.text import figures_in
        if d and not figures_in(d) and not banned_in(d):
            rows.append(S.row(f"driver:{i}", {"what": text(top_line(ctx, "What drives sales")), "text": text(d, ai=True)}))
    if rows:
        blocks.append(S.table("how_it_earns", "How it earns, in the company's own documents", [S.col("what", "Kind"), S.col("text", "In its own documents")], rows,
                              "Read by AI from the company's presentations and reports; no figure is taken from these words.", priority=2))
    elif m.header.region == "US" and not (ctx.lender or ctx.insurer):
        # us211: with no words read yet the picture stood alone on its page: the account's years stand under it
        blocks.append(year_table(ctx, "account_years", "The account over the years", [y for y in ctx.years if usable(ctx, f"st:sales@{y}")][-6:],
                                 [("Sales", "st:sales"), ("Operating costs", "st:expenses"), ("EBITDA", "st:ebitda"), ("Depreciation", "st:dep"),
                                  ("Interest, tax and other items", "st:after_ebitda"), ("Net profit", "st:profit")],
                                 "Operating costs are sales less EBITDA; the line before net profit is what lies between.", priority=2))
        blocks = [b for b in blocks if b is not None]
    plans = [p for p in biz.capex_plans if p.what][:6]
    if plans:
        prow = [S.row(f"plan:{i}", {"what": quoted(p.what, "company"), "timeline": quoted(cell_words(p.timeline), "company"),
                                    "status": text(cell_words(p.status))}) for i, p in enumerate(plans)]
        blocks.append(S.table("capex_plans", "Capex plans the company has stated", [S.col("what", "Plan"), S.col("timeline", "When"),
                                                                                    S.col("status", "Status")], prow, priority=3))
    head = H.business(m, sym, Y)
    coins = _coins(ctx)
    if coins is None and (over := DR.settled(DR.coins_over(ctx))) is not None and (kept := H.spent(m, sym, Y, ctx.lender or ctx.insurer)):
        blocks[0] = blocks[0].model_copy(update={"meta": {**blocks[0].meta, **({"headline_spans": head} if head else {})}})
        blocks.insert(0, over.model_copy(update={"meta": {**over.meta, "deck_only": True, "web_headline": head or [{"text": "The business and how it earns"}]}}))
        head = kept
    elif coins is not None and (kept := H.coins(m, sym, Y, ctx.lender or ctx.insurer)):
        # the page behind the coins is the one this section was: its bridge, its own title, and everything under it; the web page keeps it
        # as its only one
        blocks[0] = blocks[0].model_copy(update={"meta": {**blocks[0].meta, **({"headline_spans": head} if head else {})}})
        blocks.insert(0, coins.model_copy(update={"meta": {**coins.meta, "web_headline": head or [{"text": "The business and how it earns"}]}}))
        head = kept
    return section("business", "business", "The business and how it earns", head, blocks)
