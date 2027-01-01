"""F: the company deck's page 19, "What most investors miss" (company plan sections 4, 5 and 9.2, phase 3 v1): the checks of the stored
filings (flags/rules.py on the model; held ones never reach the model, X9).

- Lead: `flag_strip`, each check's company figure against its family's p10-p90 and median (the checks with an industry comparison, two or
  more); else the cards of the checks that stand out; else the cards of the checks run.
- The 3-5 that stand out (flags/rules.headlined: beyond the family's tenth on the check's side, a filed event, or the company against
  itself), each with its facts as filed (worded by template, every figure an id), the family's median and n, the two plain readings and
  the company's own explanation when one was filed. The headline says "N checks run; M stand out" (X7).
- Every check run is listed in the appendix: its period, the company's figure, the family's median, where it stands, whether it stands
  out (history included).
The page is drawn only for COMPANY_FLAGS_AUDIENCE and above (admin, then owner, then Pro, then Basic, as the owner opens it after a
lawyer's read; default admin): `allowed(audience)`. For other readers it is not drawn, and the method page says it comes in a later
release. Never a score, a rank or a verdict on the company (X8); never two checks joined into a story."""
from __future__ import annotations

import os

from ....theme_engine.docs import spec as S
from ...flags import rules as RL
from ...flags import wording as W
from ...narrative import headlines as H
from ...words import uncut, whole_end
from .. import refs as R
from .base import CARDS_MIN, Ctx, cell, quoted, section, text, usable

AUDIENCES = ("basic", "pro", "owner", "admin")       # widest first
DEFAULT_AUDIENCE = "admin"
STRIP_MIN = 2
BODY_ROWS = 8


def required(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    got = str(env.get("COMPANY_FLAGS_AUDIENCE") or DEFAULT_AUDIENCE).strip().lower()
    return got if got in AUDIENCES else DEFAULT_AUDIENCE


def allowed(audience: str, env: dict | None = None) -> bool:
    """Whether a reader of `audience` ("basic" | "pro" | "owner" | "admin"; "" for none) gets pages 19 and 20."""
    a = str(audience or "").strip().lower()
    return a in AUDIENCES and AUDIENCES.index(a) >= AUDIENCES.index(required(env))


def fact_spans(ctx: Ctx, f, which: list[int] | None = None) -> list[dict]:
    """A check's facts (all, or `which`), each a filled template, one after the other."""
    out: list[dict] = []
    for i in (which if which is not None else range(len(f.facts))):
        fa = f.facts[i]
        got = W.spans(fa.text_template_id, fa.slots, lambda slot, i=i: cell(ctx, f"flf:{slot}@{f.id}.{i}"))
        if out:
            out.append({"text": " "})
        out += got
    return _merge(out)


def _merge(sp: list[dict]) -> list[dict]:
    out: list[dict] = []
    for s in sp:
        if out and set(s) == {"text"} and set(out[-1]) == {"text"}:
            out[-1] = {"text": out[-1]["text"] + s["text"]}
        else:
            out.append(s)
    return out


def lead_facts(f) -> list[int]:
    """The facts a card prints: the fired ones first, then the measure's own, at most three."""
    fired = [i for i, fa in enumerate(f.facts) if W.fired(fa.text_template_id)]
    rest = [i for i in range(len(f.facts)) if i not in fired]
    return (fired + rest)[:3]


def industry_spans(ctx: Ctx, f) -> list[dict]:
    """The family's figure beside the check: its median, p10 to p90 and n; or "no industry comparison" and why."""
    if f.industry is not None and f.measure is not None and usable(ctx, f"fl:median@{f.id}"):
        from .lens import family_word
        fam = family_word(f.industry.family or ctx.family, ctx.model.header.region)
        what = MEASURE_WORDS.get(f.measure.unit, "")
        return [{"text": f"The {fam} median{(' ' + what) if what else ''} is "}, cell(ctx, f"fl:median@{f.id}"), {"text": ", its middle eight in ten from "},
                cell(ctx, f"fl:p10@{f.id}"), {"text": " to "}, cell(ctx, f"fl:p90@{f.id}"), {"text": ", over "}, cell(ctx, f"fl:n@{f.id}"),
                {"text": " companies; the company's is "}, cell(ctx, f"fl:value@{f.id}"), {"text": "."}]
    rule = RL.by_id().get(f.id) or {}
    if RL.absolute_fired(f):
        return [{"text": W.ABSOLUTE_WORDS}]
    if rule.get("kind") in ("event", "own", "positive") or RL.event_fired(f):
        return [{"text": "A filed event; no family figure is used."}] if rule.get("kind") != "own" else \
            [{"text": "The company against its own figures; no family figure is used."}]
    return [{"text": f"No industry comparison: {W.NO_COMPARISON_WHY}."}]


MEASURE_WORDS = {"days": "change in days", "pts": "change in points", "% a year": "yearly growth", "count": "count"}


def _name(f) -> str:
    return (RL.by_id().get(f.id) or {}).get("name") or f.id.replace("_", " ").capitalize()


def strip_name(f) -> str:
    what = MEASURE_WORDS.get(f.measure.unit if f.measure is not None else "", "")
    return _name(f) + (f": {what}" if what else "")


def _card(ctx: Ctx, f, readings: bool = True) -> dict:
    """A check's card: its facts as filed, and under them the family's figure and the two plain readings."""
    sub = industry_spans(ctx, f)
    if readings:
        sub = _merge(sub + [{"text": " " + f.readings.one + " " + f.readings.other}])
    return {"title": text(_name(f)), "text": fact_spans(ctx, f, lead_facts(f)), "sub": sub}


def _strip_rows(ctx: Ctx, flags: list) -> list[dict]:
    rules = RL.by_id()
    rows = []
    for f in flags:
        if f.measure is None or f.industry is None or not usable(ctx, f"fl:value@{f.id}") or not usable(ctx, f"fl:median@{f.id}"):
            continue
        rows.append({"name": text(strip_name(f)), "value": cell(ctx, f"fl:value@{f.id}"), "median": cell(ctx, f"fl:median@{f.id}"),
                     "p10": cell(ctx, f"fl:p10@{f.id}"), "p90": cell(ctx, f"fl:p90@{f.id}"),
                     "out": RL.in_tail(f.standing, (rules.get(f.id) or {}).get("bad"))})
    return rows


def _source_cell(fa) -> dict:
    s = fa.source
    from ...flags.wording import category_only
    # deep206deck: a filing titled only by its category ("General") is linked as "The filing", never under a word that says nothing
    c = text("The filing") if category_only(s.title) else quoted(s.title or s.kind, "filing")
    if str(s.ref or "").startswith("http"):
        c["url"] = s.ref + (f"#page={int(s.page)}" if s.page and "#" not in s.ref else "")      # cdeck5b: an annual report opens at its page
    return c


ANNUAL_ROWS = 8
# cdeck5b: a fact's template -> (what it is, in our words; the slot its figure is in, or None)
ANNUAL_WHAT = {
    "auditor_remarks.modified": ("A modified opinion", None), "auditor_remarks.going_concern": ("A going-concern doubt", None),
    "auditor_remarks.emphasis": ("An emphasis of matter", None), "auditor_remarks.caro_default": ("A default or delay in paying a lender, CARO", None),
    "auditor_remarks.caro_dues": ("Statutory dues in dispute, CARO", "amount"), "auditor_remarks.caro_loans": ("Loans or guarantees given, CARO", None),
    "auditor_remarks.kam": ("A key audit matter", None), "auditor_remarks.read": ("The auditor's report, read", None),
    "contingent_liabilities.high": ("Contingent liabilities", "amount"), "contingent_liabilities.share": ("Contingent liabilities", "amount"),
    "contingent_liabilities.amount": ("Contingent liabilities", "amount"), "contingent_liabilities.guarantees": ("Guarantees given", "amount"),
    "contingent_liabilities.dispute": ("A claim among the contingent liabilities", "amount"),
    "capitalised_costs.high": ("Borrowing costs capitalised", "cap"), "capitalised_costs.share": ("Borrowing costs capitalised", "cap"),
    "capitalised_costs.amount": ("Borrowing costs capitalised", "cap"), "capitalised_costs.finance": ("Finance costs charged to profit", "exp"),
    "cwip_stuck.aged": ("Capital work in progress open over three years", "over"),
    "cwip_stuck.ageing": ("Capital work in progress open over three years", "over"),
    "concentration.annual": ("A customer's share of revenue, as stated", None), "concentration.annual_listed": ("A share of revenue, as stated", None),
}


def annual_table(ctx: Ctx, flags: list, bid: str = "flags_annual"):
    """cdeck5b (phase 5, v2): every fact a check took from the annual report: what it is, the page it stands on, its figure and the report's
    own words (linked at that page); past ANNUAL_ROWS, the rest in the appendix."""
    rows = []
    for f in sorted(flags, key=lambda f: not RL.stands_out(f)):          # what stands out first
        for i, fa in enumerate(f.facts):
            if fa.source.kind != "annual_report" or fa.text_template_id not in ANNUAL_WHAT:
                continue
            what, slot = ANNUAL_WHAT[fa.text_template_id]
            if not fa.slots.get("quote") and not (slot and usable(ctx, f"flf:{slot}@{f.id}.{i}")):
                continue                    # deep206deck ("The auditor's report, read | 482 | –"): a row with neither words nor a figure
            words = quoted(str(fa.slots.get("quote") or ""), "filing") if fa.slots.get("quote") else text("–")
            if str(fa.source.ref or "").startswith("http"):
                words["url"] = _source_cell(fa)["url"]
            page = f"flf:page@{f.id}.{i}"
            fig = f"flf:{slot}@{f.id}.{i}" if slot else ""
            rows.append(S.row(f"flag:{f.id}:ar{i}", {
                "what": text(what), "page": cell(ctx, page) if usable(ctx, page) else text("–"),
                "fig": cell(ctx, fig) if fig and usable(ctx, fig) else text("–"), "words": words}))
    if not rows:
        return []
    cols = [S.col("what", "What the annual report states"), S.col("page", "Page", True), S.col("fig", "Figure", True),
            S.col("words", "In the report's own words")]
    how = ("Read by AI from the annual report and kept only where its words stand on the page named, word for word, and its figure is "
           "in them.")
    out = [S.table(bid, "From the annual report, page by page", cols, rows[:ANNUAL_ROWS], how, priority=3)]
    if len(rows) > ANNUAL_ROWS:
        out.append(S.table(bid + "_more", "More from the annual report", cols, rows[ANNUAL_ROWS:], how, priority=3, appendix=True))
    return out


def readings_table(ctx: Ctx, flags: list, bid: str, appendix: bool = False):
    rows = [S.row(f"flag:{f.id}", {"check": text(_name(f)), "one": text(f.readings.one), "other": text(f.readings.other)}) for f in flags]
    return S.table(bid, "Two plain readings of each", [S.col("check", "Check"), S.col("one", "One reading"), S.col("other", "Another reading")],
                   rows, "Both readings are given for every check; neither is a conclusion. The second says where the filings show more.",
                   priority=2, appendix=appendix)


def sources_table(ctx: Ctx, flags: list, bid: str, appendix: bool = True):
    rows = []
    for f in flags:
        seen = set()
        for i in lead_facts(f):
            fa = f.facts[i]
            k = (fa.source.title, fa.source.ref)
            if k in seen:
                continue
            from ...flags.wording import category_only
            if category_only(fa.source.title) and not str(fa.source.ref or "").startswith("http"):
                continue                    # deep206deck: a filing named only by its category ("General"), with no link, says nothing
            seen.add(k)
            rows.append(S.row(f"flag:{f.id}:src{i}", {"check": text(_name(f)), "src": _source_cell(fa)}))
    if not rows:
        return None
    return S.table(bid, "Where each fact is filed", [S.col("check", "Check"), S.col("src", "Filing or statement")], rows,
                   "The filing's own title, linked where the exchange holds it, or the stored statements and the years they cover.",
                   priority=3, appendix=appendix)


def said_table(ctx: Ctx, flags: list, bid: str):
    rows = [S.row(f"flag:{f.id}:said", {"check": text(_name(f)), "said": quoted(whole_end(uncut(f.company_said.quote)), "company")}) for f in flags
            if f.company_said is not None and f.company_said.quote]
    if not rows:
        return None
    return S.table(bid, "In the company's or the agency's own words", [S.col("check", "Check"), S.col("said", "As filed")], rows,
                   f"Quoted as filed with {R.filed_with(ctx.model.header.region)}, beside the check it explains.", priority=2)


def _standing_text(f) -> str:
    rule = RL.by_id().get(f.id) or {}
    if f.state == "history":
        return "History: over three years old"
    if RL.event_fired(f):
        return "Filed in the last three years"
    if rule.get("kind") == "event":
        if RL.fired(f):
            return "Filed in the last three years"
        # rel225 (Microsoft's 8-K "Departure of Directors or Certain Officers" of 5 Nov beside "Not filed in the filings stored")
        if any(fa.text_template_id.endswith((".unnamed", ".changed")) for fa in f.facts):
            return "A change was filed; the filing's title doesn't say who left"
        return "Not filed in the filings stored" if f.facts and f.facts[0].text_template_id.endswith(".none") else "Below the check's threshold"
    if rule.get("kind") == "own":
        return "Against its own figures"
    if RL.absolute_fired(f) and f.standing == "no_comparison":
        return "Above its fixed level"
    if f.standing == "no_comparison" and RL.fired(f):
        # deep206deck: "Own threshold met" beside "Stands out: No" read as a contradiction: met, with no family to judge it by
        return "Met its threshold, with no family median to compare"
    if f.standing in ("beyond_p90", "below_p10") and not RL.stands_out(f):
        # rel225: "Below the family's bottom tenth" beside "Stands out: No" read as a contradiction: the row says why
        return W.STANDING_WORDS[f.standing] + (", with the check's own threshold not met" if RL.in_tail(f.standing, rule.get("bad"))
                                               else ", which isn't the side this check tests")
    return W.STANDING_WORDS.get(f.standing, f.standing)


NUMBER_WORDS = {"3": "Three", "4": "Four", "5": "Five", "8": "Eight", "10": "Ten", "12": "Twelve"}


def period_text(f) -> str:
    """The period a check covers, in words with period labels only (C1: no figure in our words)."""
    import re
    if f.measure is None:
        if any(fa.source.kind == "annual_report" for fa in f.facts) and S._PERIOD.fullmatch(f.period.label or ""):
            return f"Annual report, year to {f.period.label}"          # cdeck5b: a remark of the annual report names its year
        return "The filings stored"
    lab = f.measure.period.label or f.period.label or ""
    two = re.fullmatch(r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4}) to ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4})", lab)
    unit = f.measure.unit
    if two:
        what = {"days": "Change in days", "pts": "Change in points"}.get(unit, "From")
        return f"{what}, {two.group(1)} to {two.group(2)}" if what != "From" else f"{two.group(1)} to {two.group(2)}"
    m = re.fullmatch(r"(\d+) (years|quarters) to ((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4})", lab)
    if m and m.group(1) in NUMBER_WORDS:
        # deep206deck (HDFC Bank's "Share count ... five years to Mar 2026: +7.8%" read as a five-year total): a rate a year says so
        return f"{NUMBER_WORDS[m.group(1)]} {m.group(2)} to {m.group(3)}" + (", a year" if str(unit or "").endswith("a year") else "")
    if S._PERIOD.fullmatch(lab):
        return lab
    return f.period.label if S._PERIOD.fullmatch(f.period.label or "") else "As stored"


def _looks(f) -> str:
    t = (RL.by_id().get(f.id) or {}).get("threshold_text") or ""
    return (t[:1].upper() + t[1:]) if t else ""


def _tile(ctx: Ctx, ref: str, label: str, sub: str) -> dict | None:
    if not usable(ctx, ref):
        return None
    return {"label": label, "value": cell(ctx, ref), "sub": [{"text": sub}], "series": []}


def all_checks_table(ctx: Ctx, flags: list, appendix: bool = False, span: int = 12, bid: str = "flags_all",
                     title: str = "Every check run on the stored filings", looks: bool = False):
    """Every check run: its period, the company's figure, the family's median, where it stands and whether it stands out; `looks` adds
    what each check looks at (its own threshold), for a short list with room for it."""
    rows = []
    for f in flags:
        out = RL.stands_out(f)
        rows.append(S.row(f"flag:{f.id}:all", {
            "check": text(_name(f)), **({"looks": text(_looks(f))} if looks else {}), "period": text(period_text(f)),
            "own": cell(ctx, f"fl:value@{f.id}") if f.measure is not None and usable(ctx, f"fl:value@{f.id}") else text("–"),
            "fam": cell(ctx, f"fl:median@{f.id}") if usable(ctx, f"fl:median@{f.id}") else text("–"),
            "where": text(_standing_text(f)), "out": text("Yes" if out else "No")}))
    return S.table(bid, title, [S.col("check", "Check")] + ([S.col("looks", "What it looks at")] if looks else []) + [S.col("period", "Period"),
                   S.col("own", "The company", True), S.col("fam", "Family median", True), S.col("where", "Where it stands"),
                   S.col("out", "Stands out")], rows,
                   ("A check stands out when its own threshold is met and it is a filed event, the company against itself, or beyond the "
                    "family's tenth.") if appendix else "", priority=2, appendix=appendix, span=span)


def flags(ctx: Ctx):
    m = ctx.model
    if not allowed(ctx.audience):
        return None
    run = [f for f in m.flags]
    if not run:
        ctx.omit("flags", "no check could run on the stored filings yet")
        return None
    head = RL.headlined(m)
    blocks = []
    strip = _strip_rows(ctx, run)
    if len(strip) >= STRIP_MIN:
        blocks.append(S.visual("flag_strip", "flag_strip", "Each check against the company's family", {"groups": strip},
                               "A row a check on its own scale: the bar is the family's middle eight in ten, the tick its median, the dot the "
                  "company (orange beyond the family's tenth).", min_h=0.6 + 0.45 * len(strip)))
    if head:
        blocks.append(S.visual("icons", "flags_out", "The checks that stand out", {"items": [_card(ctx, f) for f in head],
                                                                                   "cols": 1 if len(head) <= 3 else 2},
                               "Each card is one check: what the filings show, worded as filed; under it the family's figure and two plain "
                               "readings, neither a conclusion.", priority=1 if not blocks else 2, min_h=1.2))
        blocks.append(said_table(ctx, head, "flags_said"))
        if blocks[0].id == "flags_out" and len(head) < CARDS_MIN:
            # gold196 (the recaptured golden set, 19 Dec: one check standing out, exceptional items in 3 of 7 quarters, on a page of its
            # own; the table of every check run, too tall for what the card left, went to the appendix whole and the page was 29% drawn,
            # W6): beside fewer than CARDS_MIN cards the page keeps the checks run, what stands out and what met its threshold first, the
            # rest in the appendix, as when nothing stands out
            order = sorted(run, key=lambda f: (not RL.stands_out(f), not RL.fired(f), f.measure is None))
            blocks.append(all_checks_table(ctx, order[:BODY_ROWS]))
            if len(order) > BODY_ROWS:
                blocks.append(all_checks_table(ctx, order[BODY_ROWS:], appendix=True, bid="flags_more",
                                               title="More checks run on the stored filings"))
        else:
            blocks.append(all_checks_table(ctx, run))        # past what is left of the page, it goes to the appendix whole
        blocks.append(sources_table(ctx, head, "flags_sources"))
    else:
        order = sorted(run, key=lambda f: (not RL.fired(f), f.measure is None))       # what met its own threshold first
        if not blocks:                 # nothing stands out and too few comparisons for a strip: the counts lead, every check under them
            tiles = [t for t in (_tile(ctx, "flags:run", "Checks run", "on the stored filings"),
                                 _tile(ctx, "flags:out", "Stand out", "against the family or as filed events"),
                                 _tile(ctx, "flags:events", "Filed events looked for", "in the filings stored"),
                                 _tile(ctx, "flags:compared", "Compared with the family", "eight or more companies, the same period"))
                     if t is not None]
            blocks.append(S.visual("kpi_tiles", "flags_counts", "The checks, counted", {"tiles": tiles},
                                   "Counts of the checks only; the checks are never added up into one figure for the company.", min_h=1.4))
        blocks.append(all_checks_table(ctx, order[:BODY_ROWS]))
        if len(order) > BODY_ROWS:                  # the rest in the appendix (a table past what is left of the page would go there whole)
            blocks.append(all_checks_table(ctx, order[BODY_ROWS:], appendix=True, bid="flags_more", title="More checks run on the stored filings"))
    blocks += annual_table(ctx, run)
    return section("flags", "flags", "What most investors miss", _headline(m, head), blocks)


def _headline(m, head: list) -> list[dict] | None:
    one = len(head) == 1 and len(RL.standouts(m)) == 1
    return H.first(m, [H.Ref("flags:out"), " of the ", H.Ref("flags:run"), " checks run on the stored filings " + ("stands" if one else "stand")
                       + " out against the family or as filed events"] if head else [H.Ref("flags:run"), " checks run on the stored filings; none stand out against the family "
                                                    "or as filed events"])
