"""F: the company deck's page 14, "Management: said and done" (company plan section 4, phase 2): what management said on its calls it would
do, and what the filed figures later showed (the report card's promise tracker, report_card.view, carried into model.management by
builder A's figures/business.py), and the changes of its officers (CFO, company secretary, MD or CEO, independent directors, auditor)
with the reasons filed.

Counts only: met, missed, pending, can't check. Never a score, rank or letter (plan 9.1: the report card's score has no field in the model).
A promise is the company's words (its quote, target and actual are printed as they are, as another's words); its result is the tracker's
word. A company with no promise read from its calls and no officer change filed has no page: it is named on the method page (not read
yet). cfix191: one with no promise read and fewer than CARDS_MIN changes keeps its page (a change filed is material), led by the changes
counted by kind, then each change as a card and as a table row with its reason and filing. Nothing here computes a number: the counts
are "mgmt:*" ids of the model."""
from __future__ import annotations

import re

from ....theme_engine.docs import spec as S
from .. import refs as R
from ...narrative import headlines as H
from .base import CARDS_MIN, Ctx, card_cols, cell, quoted, section, text, usable

RESULT_WORDS = {"met": "Met", "missed": "Missed", "pending": "Pending", "unchecked": "Can't check yet"}
NEAR = "Met, just under"             # within the report card's tolerance of the least that was said
NO_FIGURE = "Not checked"            # R211: its period is over and reported, and no filed figure is set against it (ov r1: "No figure filed" of a tax rate the deck prints)
NO_TARGET = "No figure named"        # ov r1 (Sun Pharma, "sales growth in the mid to high single digits": "No figure filed", over a filed growth): it named none to settle
NO_PERIOD = "No period named"          # ov252: no year or quarter was said, so no filed figure can ever settle it ("Can't check yet" said it would)
REPORTED_DAYS = 75                   # as report_card.check: a year's or quarter's results are out within this many days of its end
TILE_SUBS = {"met": "the filed figures reached what was said", "missed": "the filed figures fell short",
             "pending": "its period has not ended yet", "unchecked": "no filed figure says yet"}
ROWS_ON_PAGE = 8
CARDS_ON_PAGE = 8                # R210: the promises a page shows as cards while none is settled
ROWS_WITH_CHANGES = 5            # the promises on the page when the officers' changes share it
CHANGES_ON_PAGE = 6
CHANGES_TABLE = 3
QUOTE_WORDS = 110
ROLE_WORDS = {"CFO": "Chief financial officer", "CS": "Company secretary", "CEO/MD": "Managing director or CEO",
              "independent director": "Independent director", "auditor": "Auditor"}
KIND_WORDS = {"resigned": "resigned", "appointed": "appointed", "term_ended": "term ended"}
ORDER = {"missed": 0, "met": 1, "pending": 2, "unchecked": 3}


SAID_WORDS = 120          # of a promise, in its row and on its card (ov r1: at 90 TCS' "about 50 basis points in the second half" lost its unit)


def _cut(t: str, n: int) -> str:
    from ....theme_engine.narrative.text import whole_clause
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else whole_clause(t, n)


_SCANNED = re.compile(r"[^\w\s.\"“”'’…]{3,}|[)\]](?=[(\[])|(?<![\w.@/])[a-z]{2,}\.[a-z]{2,}(?![\w./@])")


def says_something(quote: str) -> bool:
    """ov r1: whether a call's quote has at least three words of its own, its speaker's name left out, and none the scan of a filed page garbled
    (Hindustan Unilever: "in the range of 22')(, to 2396.", "fir.st half": a figure nobody said)."""
    if _SCANNED.search(re.sub(r"\.{3,}", "…", str(quote or ""))):
        return False
    t = re.sub(r"^(?:[A-Z][\w.'’-]*\s+){0,3}[A-Z][\w.'’-]*:\s*", "", " ".join(str(quote or "").split()))
    return len(re.findall(r"[A-Za-z]{2,}", t)) >= 3


def no_reason(c) -> str:
    """cdeck3b (builder A's reason_state): the words for a change with no reason quoted: its summary gives none and the letter is not read
    ("Not read yet: the letter"), or none is filed for it (an appointment, a term that ended)."""
    st = getattr(c, "reason_state", None)
    if st == "not_read":
        return "Not read yet: the letter states it"
    return "Not filed for this change" if st == "not_filed" else "No reason filed"


_PERIODS = re.compile(r"\b(?:FY|Q[1-4]|H[12]|CY)\W?\d*\b|\b(?:19|20)\d\d\b|\b\d+(?:\s?(?:to|-|–)\s?\d+)?[ -](?:years?|months?|quarters?|weeks?|days?)\b|\b\d{1,2}(?:st|nd|rd|th)?\s(?:"
                      r"Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*", re.I)


def names_a_figure(what: str) -> bool:
    """ov r1 (Apollo Hospitals: "Start-up losses of about ₹150 crore expected ...", "No figure named"): a promise's own words hold a figure that is no date."""
    return bool(re.search(r"\d", _PERIODS.sub(" ", str(what or ""))))


_N = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|eighteen|few|couple of)"
_SPAN = re.compile(rf"\b(?:in|over|within|for) (?:the )?(?:next |coming )?(?:about |around )?{_N}(?:(?: to | or |-|–){_N})? (?:years?|quarters?|months?)\b", re.I)


def when_said(p) -> str:
    """The period a promise is for, in the company's words: a year or quarter, else the span its own sentence names. ov r1 (Bharti Airtel: "about a gigawatt
    in three to four years", over "no period")."""
    if t := str(p.period or "").strip():
        return "for " + t
    m = _SPAN.search(str(getattr(p, "what", "") or "")) or _SPAN.search(str(getattr(p, "quote", "") or ""))
    return m.group(0)[:1].lower() + m.group(0)[1:] if m else ""


def result_words(ctx: Ctx, p) -> str:
    """R211 (Reliance's promises for the year to March 2023 still read "Can't check yet" in December 2026): a promise with no filed figure is
    waited for only while its period may still be reported; once its results have been out, the word says no filed figure settles it."""
    if p.result == "met" and getattr(p, "near", False):        # ov r1 (Bajaj Finance, a return on equity of "19 to 20%", 18.1% filed: "Met", and "the filed figures reached what was said")
        return NEAR
    if p.result != "unchecked":
        return RESULT_WORDS.get(p.result, RESULT_WORDS["unchecked"])
    if not str(p.period or "").strip():
        return RESULT_WORDS["unchecked"] if when_said(p) else NO_PERIOD
    from datetime import date

    from .... import report_card as RC
    try:
        h = ctx.model.header
        today, said = date.fromisoformat(str(h.prices_as_of or h.built_at or "")[:10]), date.fromisoformat(str(p.said_on or "")[:10]) if p.said_on else None
    except ValueError:
        return RESULT_WORDS["unchecked"]
    if not str(p.target or "").strip() and not names_a_figure(p.what):
        return NO_TARGET
    fye = h.fye_month or 3
    per = RC.parse_period(p.period, said, fye)
    return NO_FIGURE if per and (today - RC.period_end(per, fye)).days >= REPORTED_DAYS else RESULT_WORDS["unchecked"]


def _alike(ctx: Ctx, order: list[int]) -> list[tuple[int, str]]:
    """ov r1 (Tata Power: three rows "13 Oct 2026, Independent director, Term ended", nothing else on them): the changes in their order, the ones that
    print the same words on one line with their number after the role: [(the first's index, its role)]."""
    from ....theme_engine.narrative.text import number_word
    cs = ctx.model.management.changes
    same: dict[tuple, list[int]] = {}
    for c in order:
        x = cs[c]
        same.setdefault((x.date, x.role, x.kind, x.reason_quote or no_reason(x)), []).append(c)
    out = []
    for xs in same.values():
        who = {" ".join(cs[c].who.lower().split()) for c in xs}
        n = len(who) if "" not in who else 0                  # the people named in the filings; one with no name read may be a second filing on the same one
        out.append((xs[0], ROLE_WORDS.get(cs[xs[0]].role, cs[xs[0]].role) + (f" ({number_word(n)} of them)" if n > 1 else "")))
    return out


def management(ctx: Ctx):
    m = ctx.model
    mg = m.management
    if not mg.promises and not mg.changes:
        ctx.omit("management", "no promise from its calls has been read yet and no change of its officers is filed")
        return None
    blocks = []
    if mg.promises:
        subs = {**TILE_SUBS, **({"met": "the filed figures reached what was said, or came very close"} if any(getattr(p, "near", False) for p in mg.promises) else {})}
        tiles = [{"label": RESULT_WORDS[k], "value": cell(ctx, f"mgmt:{k}"), "sub": [{"text": subs[k]}], "series": []}
                 for k in ("met", "missed", "pending", "unchecked")]
        show: list[int] = []
        settled = any(p.result in ("met", "missed") for p in mg.promises)
        if settled:
            blocks.append(S.visual("kpi_tiles", "promise_counts", "What management said, and what the filings showed",
                                   {"tiles": tiles}, "Each tile counts the promises from the company's calls by what the filed figures "
                                                     "showed later. Counts only: no score is kept or printed.", min_h=1.4))
        # ov r1 (UltraTech Cement: 24 promises to October 2026, the eight on the page from March and May 2025): the latest said first, of one result
        order = sorted(range(len(mg.promises)), key=lambda i: str(mg.promises[i].said_on or ""), reverse=True)
        order.sort(key=lambda i: ORDER.get(mg.promises[i].result, 4))
        rows = []
        # (Voltas: "7 promises read from its calls" over a table of five of them at the back): with none settled the table is the appendix's, and whole
        for i in order[:ROWS_WITH_CHANGES if mg.changes else ROWS_ON_PAGE] if settled else order:
            p = mg.promises[i]
            rows.append(S.row(f"promise:{i}", {
                "what": quoted(_cut(p.what, SAID_WORDS), "company"), "said": cell(ctx, f"mgmt:said_on@{i}") if usable(ctx, f"mgmt:said_on@{i}") else text("–"),
                "target": quoted(_cut(p.target, 40) or "–", "company"),
                "for": quoted(p.period.strip() or when_said(p)[:1].upper() + when_said(p)[1:], "company") if when_said(p) else text(NO_PERIOD), "actual": quoted(_cut(p.actual, 40) or "–", "company"),
                "result": text(result_words(ctx, p))}))
        if not settled:
            # R210 (the owner's look at BHARTIARTL's deck: tiles of 0, 0, 0 and 6 over a table whose every row said "Can't check yet"): with none
            # settled the promises themselves lead, a card each in the company's words, and the table of results waits in the appendix
            show = order[:4 if mg.changes else CARDS_ON_PAGE]
            items = [{"date": cell(ctx, f"mgmt:said_on@{i}") if usable(ctx, f"mgmt:said_on@{i}") else text("On a call"),
                      "name": quoted(_cut(mg.promises[i].what, SAID_WORDS), "company"),
                      "kind": quoted(f"Named: {_cut(mg.promises[i].target, 60)}" + f", {when_said(mg.promises[i]) or 'no period'}", "company") if (mg.promises[i].target or "").strip()
                      else text(result_words(ctx, mg.promises[i]))} for i in show]
            blocks.append(S.visual("event_line", "promises_line", "What management said on its calls" + (", the latest first" if len(order) > len(show) else ""), {"items": items, "cols": card_cols(len(items))},
                                   "Each card is one thing the company said it would do, with the day it said so. No filed figure settles any of "
                                   "them yet.", min_h=1.6))
        if settled or len(order) > len(show):
            blocks.append(S.table("promises", "The promises, as said", [S.col("what", "What was said"), S.col("said", "Said on"),
                                  S.col("target", "What it named"), S.col("for", "For"), S.col("actual", "What was filed"), S.col("result", "Result")], rows,
                                  "The company's own words on its calls, and the filed figure for the period; missed first.",
                                  priority=2 if settled else 3, appendix=not settled))
        quotes, said_once = [], set()
        for i, p in enumerate(mg.promises):
            # ov r1 (Tata Power: one sentence of a call, twice, under one date: two targets were read from it): a quote is printed once a day
            # (UltraTech Cement: "Atul Daga: '27."): and one with no words in it but its speaker's name says nothing on its own
            if not says_something(p.quote) or (k := (p.said_on, " ".join(p.quote.split()).lower())) in said_once:
                continue
            said_once.add(k)
            src = p.source_ref
            quotes.append(S.row(f"quote:{i}", {"said": cell(ctx, f"mgmt:said_on@{i}") if usable(ctx, f"mgmt:said_on@{i}") else text("–"),
                                               "quote": quoted(_cut(p.quote, QUOTE_WORDS), "company"),
                                               "src": ({"text": "Source", "url": src.ref} if src and src.ref.startswith("http") else text("–"))}))
        if quotes:
            blocks.append(S.table("promise_quotes", "Every promise, in the company's words", [S.col("said", "Said on"), S.col("quote", "Quote"),
                                  S.col("src", "Source")], quotes, priority=3, appendix=True))
    # cfix191 (the live MARUTI deck's page 16: one card on an empty page): a change filed is material and stays in the body for every
    # reader; deep206deck: with no promise read and fewer than base.CARDS_MIN changes, they are a table on the filings page (below)
    few = not mg.promises and len(mg.changes) < CARDS_MIN
    if few:
        # deep206deck (Maruti: a page of four count tiles, 1, 1, 0 and 0, over one auditor's resignation): one or two changes and no promise
        # read are a few lines, not a page: they join the filings page (base.join; the method page says where), as the risks named do
        order = sorted(range(len(mg.changes)), key=lambda j: str(mg.changes[j].date or ""), reverse=True)
        rows = [S.row(f"change:{c}", {"date": cell(ctx, f"mgmt:change_on@{c}"),
                                      "role": text(role),
                                      "kind": text(KIND_WORDS.get(mg.changes[c].kind, mg.changes[c].kind).capitalize()),
                                      "why": quoted(_cut(mg.changes[c].reason_quote, 70), "filing") if mg.changes[c].reason_quote
                                      else text(no_reason(mg.changes[c]))}) for c, role in _alike(ctx, order)]
        ctx.join("management", ("events", "ownership"), S.table(
            "officer_changes_table", "Changes of officers filed", [S.col("date", "Date"), S.col("role", "Role"), S.col("kind", "Change"),
                                                                    S.col("why", "Reason filed")], rows,
            f"As filed with {R.filed_with(ctx.model.header.region)}, with the reason where the filing gives one.", priority=2),
            "no promise from its calls has been read yet, and its changes of officers are too few to fill a page of their own")
        return None
    if mg.changes:
        order = sorted(range(len(mg.changes)), key=lambda j: str(mg.changes[j].date or ""), reverse=True)
        if not mg.promises:             # no promise read: the changes lead (after their counts when few), a card each
            items = [{"date": cell(ctx, f"mgmt:change_on@{c}"),
                      "name": text(f"{role}: {KIND_WORDS.get(mg.changes[c].kind, mg.changes[c].kind)}"),
                      "kind": quoted(_cut(mg.changes[c].reason_quote, 90), "filing") if mg.changes[c].reason_quote else text(no_reason(mg.changes[c]))}
                     for c, role in _alike(ctx, order)[:CHANGES_ON_PAGE]]
            blocks.append(S.visual("event_line", "officer_changes", "Changes of officers, newest first",
                                   {"items": items, "cols": card_cols(len(items))},
                                   "Each card is one filed change: its date, the role and the reason given in the filing, where one is.",
                                   min_h=1.6))
        rows = [S.row(f"change:{c}", {"date": cell(ctx, f"mgmt:change_on@{c}"),
                                      "role": text(role),
                                      "kind": text(KIND_WORDS.get(mg.changes[c].kind, mg.changes[c].kind).capitalize()),
                                      "why": quoted(_cut(mg.changes[c].reason_quote, 70), "filing") if mg.changes[c].reason_quote else text(no_reason(mg.changes[c])),
                                      "src": {"text": "Filing", "url": mg.changes[c].url} if str(mg.changes[c].url).startswith("http") else text("–")})
                for c, role in _alike(ctx, order)]
        on_page = CHANGES_TABLE if mg.promises else CHANGES_ON_PAGE
        cols = [S.col("date", "Date"), S.col("role", "Role"), S.col("kind", "Change"), S.col("why", "Reason filed"), S.col("src", "Source")]
        if mg.promises:
            blocks.append(S.table("officer_changes_table", "Changes of officers, newest first", cols, rows[:on_page],
                                  f"As filed with {R.filed_with(ctx.model.header.region)}, with the reason where the filing gives one.", priority=2))
        if len(rows) > on_page or not mg.promises:
            blocks.append(S.table("officer_changes_all", "Every change of officers filed", cols, rows, priority=3, appendix=True))
    return section("management", "management", "Management: said and done", _headline(ctx), blocks)


def _headline(ctx: Ctx) -> list[dict] | None:
    m = ctx.model
    one = next((p.result for p in m.management.promises if p.result in ("met", "missed")), "")
    return H.first(m,
                   # ov r1: "Of the 1 promise from its calls the filings can settle, 0 were met and 1 missed"
                   [H.Count("mgmt:promises", " promise read from its calls, and by the filings it was " + one,
                            " promises read from its calls; the one the filings can settle was " + one)] if one and R.value(m, "mgmt:checked") == 1 else None,
                   # cfix191: a count of one takes the singular ("1 change of its officers filed", gates/reading W5)
                   ["Of the ", H.Count("mgmt:checked", " promise", " promises"), " from its calls the filings can settle, ",
                    H.Count("mgmt:met", " was met", " were met"), " and ", H.Ref("mgmt:missed"), " missed"]
                   if usable(ctx, "mgmt:checked") and (ctx.model.management.promises and
                                                      any(p.result in ("met", "missed") for p in m.management.promises)) else None,
                   [H.Count("mgmt:promises", " promise", " promises"), " read from its calls, ", H.Ref("mgmt:pending"), " still in "
                    + ("its" if sum(1 for p in m.management.promises if p.result == "pending") == 1 else "their") + " period"]
                   if any(p.result == "pending" for p in m.management.promises) else None,
                   [H.Count("mgmt:promises", " promise read from its calls; no filed figure settles it yet",
                            " promises read from its calls; no filed figure settles any of them yet")]
                   if m.management.promises else None,
                   [H.Count("mgmt:changes", " change of its officers filed", " changes of its officers filed"), ", the latest on ",
                    H.Ref("mgmt:change_on@" + str(_latest_change(m)))]
                   if m.management.changes else None)


def _latest_change(m) -> int:
    cs = m.management.changes
    return max(range(len(cs)), key=lambda j: str(cs[j].date or "")) if cs else 0
