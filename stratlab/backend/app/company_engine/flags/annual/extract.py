"""D: "What most investors miss" v2 (company plan 5.1, 10 and 11 phase 5): the facts of a company's annual report, read by AI from the
sections builder A's finder locates (flags/annual/finder.py), each kept only when it is checked against the page it cites.

How a report is read (`read`):
- The located sections are put in four groups, one AI call each at most (plan 10: about 3-6 calls a company a year on targeted sections):
  "auditor" (the auditor's report, its key audit matters and emphasis of matter, the CARO annexure), "contingent" (the note on contingent
  liabilities and guarantees), "capex" (the CWIP ageing schedule and the borrowing costs capitalised) and "concentration" (the segment note's
  major customers). A group the finder did not locate is "not_found"; nothing is asked for it.
- Every AI call is counted in a per-day budget across the app (ANNUAL_READS_PER_DAY, default PER_DAY, a settings row) before it is made; past
  it the group is "not_read" with why ("budget"), and the next run tries it again. A failed or unreadable reply is "not_read" with why too.
  Nothing is ever guessed: a group not read says so, and its checks are not run.
- The AI is asked for each fact's kind, its figure as written, its unit, a verbatim quote and the page the quote is on. A fact is kept only
  when (`check_fact`, intel/kpi_collect's rules):
  1. its kind is one the group asks for, and its page is one of the pages it was given;
  2. its quote (words, at most QUOTE_MAX characters) stands on that page word for word (kpi_collect.locate: spacing, case, quote marks and
     the rupee glyph aside), never on another page;
  3. its kind's own words are in the quote or before it on the page (an emphasis of matter under its heading, a dispute in the CARO table
     of disputed dues), and a statement that there is none ("has not defaulted", "no single customer") is never read as one;
  4. a figure (an amount or a share) is a number of the quote (kpi_collect.written / numbers), in its unit written on the page beside or
     above it (kpi_collect.in_unit: an amount needs its scale and the rupee), and of the report's own year: its table's heading column
     (kpi_collect.column), else the last period heading above it on the page, else the first figure of its row (the current year is the
     first column of Ind AS statements). The CWIP ageing row's columns are read by their place (under three years, more than three years,
     total).
  A fact that fails is dropped with why (kept for Admin, bounded), never printed.
- Amounts are kept in ₹ crore (the model's unit), shares in %. The page's own heading names the basis (consolidated or standalone) when it
  says one.

What is kept (`run`, `stored`): the shared store, kind KIND, one entry a company ({"report": AnnualReport, "held": [...]}), the latest
report only (read once a year: a report already read is not asked again, except its groups not read for the budget or a failed reply).
Builder A's batch (flags/annual/batch.py, the idle turn) calls `run` with the document and its located pages; `due` says whether it would
read anything. `attach` puts the stored read on a model (serve.build), with its hash in the model's input hashes. Nothing is held in this
process between calls: one document's located pages at a time."""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date, datetime, timezone
from typing import Callable, Iterable

from ...contracts import AnnualFact, AnnualReport, AnnualSection

KIND = "company:annual_reads"
DAY_KEY = "company:annual:day"          # {"<YYYY-MM-DD>": calls}: today's AI calls across the app
PER_DAY = 25                            # AI calls a day (plan 10: about 25 a day across Jul-Oct); ANNUAL_READS_PER_DAY overrides
MAX_CALLS = 4                           # one a group, so at most four a company a year
PAGE_CHARS = 9_000                      # a page's text sent at most
GROUP_CHARS = 24_000                    # a group's pages sent at most
MAX_PAGES = 6                           # pages a group sends at most
MAX_ITEMS = 16                          # items of a reply looked at
MAX_FACTS = 10                          # facts a group keeps at most
QUOTE_MAX = 400
WINDOW = 1500                           # characters above a quote where its heading (words, a period) may stand
AFTER = 300                             # ...and after it, where its unit may stand
HELD_KEPT = 30
RETRY = frozenset({"budget", "ai", "reply"})

GROUPS = ("auditor", "contingent", "capex", "concentration")
GROUP_WORDS = {"auditor": "the auditor's report and the CARO annexure", "contingent": "the note on contingent liabilities",
               "capex": "the capital work in progress ageing and the borrowing costs capitalised",
               "concentration": "the segment note's major customers"}

# kind -> (group, check, value: None | "amount" | "opt_amount" | "share", what the AI is asked for)
KINDS: dict[str, tuple[str, str, str | None, str]] = {
    "modified": ("auditor", "auditor_remarks", None, "the sentence stating a qualified or adverse opinion, or a disclaimer of opinion"),
    "going_concern": ("auditor", "auditor_remarks", None, "the sentence stating a material uncertainty about the company as a going concern"),
    "emphasis": ("auditor", "auditor_remarks", None, "each emphasis of matter paragraph's first sentence (\"We draw attention to ...\")"),
    "kam": ("auditor", "auditor_remarks", None, "each key audit matter's title or first sentence"),
    "caro_default": ("auditor", "auditor_remarks", "opt_amount", "the CARO sentence or table row stating a default or delay in repaying "
                     "loans, borrowings or interest to a lender (never a sentence saying there was none)"),
    "caro_dues": ("auditor", "auditor_remarks", "amount", "each CARO table row of statutory dues not deposited because of a dispute, with "
                  "its amount (the largest three)"),
    "caro_loans": ("auditor", "auditor_remarks", "opt_amount", "the CARO sentence stating loans, advances or guarantees the company gave "
                   "during the year, with the amount where stated (never a sentence saying it gave none)"),
    "total": ("contingent", "contingent_liabilities", "amount", "the total of contingent liabilities not acknowledged as debt at the year's "
              "end (the current year's column)"),
    "guarantees": ("contingent", "contingent_liabilities", "amount", "guarantees given at the year's end, where stated as their own line"),
    "dispute": ("contingent", "contingent_liabilities", "amount", "each of the three largest tax or legal claims listed, with its amount"),
    "capitalised": ("capex", "capitalised_costs", "amount", "the borrowing costs capitalised during the year"),
    "finance_costs": ("capex", "capitalised_costs", "amount", "the finance costs (interest) charged to profit for the year, where stated "
                      "beside the amount capitalised"),
    "cwip_total": ("capex", "cwip_stuck", "amount", "the total of capital work in progress in the ageing schedule at the year's end (the "
                   "Total row)"),
    "cwip_over_3y": ("capex", "cwip_stuck", "amount", "the amount of capital work in progress open for more than three years in the ageing "
                     "schedule at the year's end (the Total row's \"More than 3 years\" column)"),
    "customer": ("concentration", "concentration", "share", "a single customer's share of revenue, as a percentage stated"),
    "government": ("concentration", "concentration", "share", "the government's (or government bodies') share of revenue, as a percentage "
                   "stated"),
    "segment": ("concentration", "concentration", "share", "the largest segment's share of revenue, as a percentage stated"),
}

# a kind's own words: in its quote ("q") or above it on its page or its section's earlier pages ("near")
WORDS = {
    "modified": ("under", ""),
    "going_concern": ("under", ""),
    "emphasis": ("under", ""),
    "kam": ("under", ""),
    "caro_default": ("q", r"default|delay"),
    "caro_dues": ("near", r"disput"),
    "caro_loans": ("q", r"\bloans?\b|advances?|guarantee|security"),
    "total": ("near", r"contingent"),
    "guarantees": ("q", r"guarantee"),
    "dispute": ("q", r"claim|disput|demand|tax|litigation|suit|proceeding"),
    "capitalised": ("q", r"capitali[sz]"),
    "finance_costs": ("q", r"finance cost|interest"),
    "cwip_total": ("near", r"capital work|\bcwip\b|projects? in progress"),
    "cwip_over_3y": ("near", r"capital work|\bcwip\b|projects? in progress"),
    "customer": ("q", r"customer|client"),
    "government": ("q", r"government|\bgovt\b|public sector|\bpsus?\b|state[- ]owned"),
    "segment": ("q", r"segment"),
}
# a statement that there is none, never read as one
NEGATIVE = {
    "modified": r"\bunmodified\b|\bunqualified\b|opinion is not modified|not modified in respect",
    "going_concern": r"no material uncertaint|not aware of any material uncertaint|does not (?:exist|indicate)",
    "kam": r"key audit matters are those matters",
    "caro_default": r"not\s+defaulted|no\s+defaults?\b|not\s+been\s+any\s+default|(?:is|are|was|were)\s+no\s+(?:default|delay)|without any "
                    r"(?:default|delay)|regular in (?:the )?repayment|not applicable",
    "caro_dues": r"there (?:is|are|were) no|\bnil\b|not applicable",
    "caro_loans": r"has not (?:granted|made|given|provided)|not granted|\bno loans?\b|not made any|not provided any|not given any|not applicable",
    "customer": r"no (?:single )?customer|none of the customers|not more than|less than|does not exceed|no other customer",
    "government": r"not more than|less than|does not exceed",
}
# the auditor's report's own headings: a remark of these kinds stands under its own heading (the last one above it), or names itself
HEADINGS = (("going_concern", r"material\s+uncertainty\s+relat\w+\s+to\s+going\s+concern"), ("emphasis", r"emphasis\s+of\s+matters?"),
            ("kam", r"key\s+audit\s+matters?"), ("modified", r"basis\s+for\s+(?:qualified|adverse)\s+opinion|basis\s+for\s+disclaimer"),
            ("other", r"other\s+matters?\b|information\s+other\s+than|responsibilit(?:y|ies)\s+(?:of|for)|report\s+on\s+other\s+legal|"
                      r"annexure"))
UNDER = frozenset({"going_concern", "emphasis", "kam", "modified"})
OWN_WORDS = {"going_concern": r"going\s+concern", "emphasis": r"emphasis\s+of\s+matter", "kam": r"key\s+audit\s+matter",
             "modified": r"qualified\s+opinion|adverse\s+opinion|disclaimer\s+of\s+opinion|do\s+not\s+express\s+an\s+opinion|"
                         r"except\s+for\s+the\s+effects?"}


def _under(kind: str, quote: str, above: str) -> bool:
    """Whether a remark of `kind` stands under its own heading (the last of HEADINGS above it), or its quote names it."""
    if re.search(OWN_WORDS[kind], quote, re.I):
        return True
    last, at = None, -1
    for k, rx in HEADINGS:
        for m in re.finditer(rx, above, re.I):
            if m.start() > at:
                last, at = k, m.start()
    return last == kind


# ---------- the budget ----------
def per_day(env: dict | None = None) -> int:
    env = os.environ if env is None else env
    try:
        return max(0, int(env.get("ANNUAL_READS_PER_DAY") or PER_DAY))
    except (TypeError, ValueError):
        return PER_DAY


def _db():
    from .... import db
    return db


def _day(now: datetime | None = None) -> str:
    from datetime import timedelta
    return ((now or datetime.now(timezone.utc)) + timedelta(hours=5, minutes=30)).date().isoformat()      # the day in India


def used(now: datetime | None = None) -> int:
    try:
        got = json.loads(_db().get_setting(DAY_KEY) or "{}")
    except (ValueError, TypeError):
        got = {}
    return int(got.get(_day(now)) or 0) if isinstance(got, dict) else 0


def take(now: datetime | None = None, cap: int | None = None) -> bool:
    """One more of today's AI calls, counted when it fits under the day's cap."""
    cap = per_day() if cap is None else cap
    n = used(now)
    if n >= cap:
        return False
    _db().set_setting(DAY_KEY, json.dumps({_day(now): n + 1}))
    return True


def status(now: datetime | None = None) -> dict:
    """For Admin: today's AI calls on annual reports and the day's cap."""
    return {"used": used(now), "per_day": per_day(), "calls_a_company": MAX_CALLS}


# ---------- the document ----------
def year_end_of(doc: dict) -> date | None:
    """The year the report covers: the document's own "year_end" when given, else the March before it was filed (India's year)."""
    got = str(doc.get("year_end") or "")[:10]
    try:
        if got:
            return date.fromisoformat(got)
        filed = date.fromisoformat(str(doc.get("filed_at") or "")[:10])
    except ValueError:
        return None
    return date(filed.year if filed.month >= 4 else filed.year - 1, 3, 31)


def group_of(name: str) -> str | None:
    """The group a finder's section name falls in (its words: "caro", "key_audit_matters", "contingent_liabilities", "cwip_ageing", ...)."""
    n = str(name or "").lower()
    if any(w in n for w in ("caro", "auditor", "audit_report", "key_audit", "kam", "emphasis", "eom", "opinion")):
        return "auditor"
    if "contingent" in n:
        return "contingent"
    if any(w in n for w in ("cwip", "capital_work", "capital work", "borrowing_cost", "borrowing cost", "capitalis", "capitaliz")):
        return "capex"
    if any(w in n for w in ("segment", "customer", "concentration")):
        return "concentration"
    return None


def _pages_of(value) -> list[tuple[int, str]]:
    out = []
    for x in value or []:
        if isinstance(x, dict):
            p, t = x.get("page"), x.get("text") or x.get("body")
        elif isinstance(x, (list, tuple)) and len(x) == 2:
            p, t = x
        else:
            continue
        try:
            p = int(p)
        except (TypeError, ValueError):
            continue
        if p >= 1 and isinstance(t, str) and t.strip():
            out.append((p, t))
    return out


def grouped(located: dict) -> dict[str, dict[int, str]]:
    """{group: {page: its text}} of the located sections (a page found twice keeps both parts, once each), in the order given (the first
    are sent first when a group has more pages than a call takes)."""
    out: dict[str, dict[int, str]] = {}
    for name, value in (located or {}).items():
        g = group_of(name)
        if g is None:
            continue
        pages = out.setdefault(g, {})
        for p, t in _pages_of(value):
            had = pages.get(p, "")
            if t in had:
                continue
            pages[p] = t if had in t else had + "\n" + t      # two parts of one page (a section's text starts at its heading): both kept
    return {g: ps for g, ps in out.items() if ps}


def _sent(pages: dict[int, str]) -> dict[int, str]:
    """The pages a group sends, in page order: the first MAX_PAGES given, each at most PAGE_CHARS, GROUP_CHARS in all."""
    out, total = {}, 0
    for p, t in list(pages.items())[:MAX_PAGES]:
        t = t[:PAGE_CHARS]
        if total + len(t) > GROUP_CHARS:
            t = t[:max(0, GROUP_CHARS - total)]
        if not t:
            break
        out[p] = t
        total += len(t)
    return dict(sorted(out.items()))


# ---------- builder A's located sections (flags/annual/finder.py SCHEMA, kept by batch.py) ----------
# the order a group's sections are sent in: the auditor's remarks of either basis first (a qualified opinion or an emphasis of matter is
# often in the standalone report only), the CARO clauses of interest, then the key audit matters of the basis read; a note of the
# basis read (consolidated where the report has one), else of the other
AUDITOR_ORDER = (("modified_opinion", "both"), ("eom", "both"), ("caro", "standalone"), ("caro", "consolidated"), ("caro", ""),
                 ("kam", "pref"), ("kam", "other"))
NOTE_ORDER = (("contingent_liabilities",), ("cwip_ageing", "borrowing_costs_capitalised"), ("major_customers", "segments"))


def _caro_pages(sec: dict) -> list[list]:
    """A CARO section's pages of clauses (iii) loans, (vii) disputed dues and (ix) defaults, and the page after (vii)'s (its table runs
    on); all its pages when no clause was told."""
    parts = [p for p in sec.get("parts") or [] if isinstance(p, (list, tuple)) and len(p) == 2]
    cl = sec.get("clauses") or {}
    want = {int(v) for v in cl.values() if isinstance(v, int)}
    if "vii" in cl and isinstance(cl["vii"], int):
        want.add(int(cl["vii"]) + 1)
    return [p for p in parts if int(p[0]) in want] if want else parts


def from_finder(value: dict | None) -> tuple[dict, dict, dict]:
    """Builder A's stored value (finder.locate) as `read` takes it: (the document, {name: [(page, text)]} in the order to send, {page: its
    section's basis})."""
    from . import finder                                 # builder A's helpers: the stored value is read only through them
    value = value or {}
    bases = {s.get("basis") or "" for k in finder.KINDS for s in finder.sections(value, k) if isinstance(s, dict)}
    pref = "consolidated" if "consolidated" in bases else "standalone" if "standalone" in bases else ""
    other = "standalone" if pref == "consolidated" else "consolidated"

    class _By:
        @staticmethod
        def get(key):
            return finder.section(value, key[0], key[1])
    by = _By()
    located: dict[str, list] = {}
    basis_of: dict[int, str] = {}

    def add(name: str, sec: dict | None, parts: list | None = None):
        if not sec:
            return
        got = _pages_of(parts if parts is not None else sec.get("parts"))
        if got:
            located[name] = got
            for p, _t in got:
                basis_of.setdefault(p, sec.get("basis") or "")
    for kind, which in AUDITOR_ORDER:
        bs = {"both": (pref, other, ""), "pref": (pref,), "other": (other, "")}.get(which, (which,))
        for b in bs:
            sec = by.get((kind, b))
            if sec is not None and f"{kind}:{b}" not in located:
                add(f"{kind}:{b}", sec, _caro_pages(sec) if kind == "caro" else None)
    for kinds in NOTE_ORDER:
        for kind in kinds:
            sec = by.get((kind, pref)) or by.get((kind, other)) or by.get((kind, ""))
            add(f"{kind}:{(sec or {}).get('basis') or ''}", sec)
    doc = dict(value.get("doc") or {})
    if isinstance(value.get("units"), dict):           # the statements' own unit line on each basis, where the finder keeps it
        doc["units"] = {str(k): str(v)[:80] for k, v in value["units"].items()}
    return doc, located, basis_of


# ---------- the AI ----------
SYSTEM = """You copy facts out of pages of an Indian listed company's annual report, word for word. You never work a figure out, never
round, never guess and never fill in a fact that is not stated.

Reply with JSON only: {"items": [{"kind": "...", "value": "...", "unit": "...", "quote": "...", "page": 0}]}
- kind: one of the KINDS listed.
- quote: the exact words of ONE page, copied character for character (one sentence, or one row of a table with its label), at most 300
  characters. The quote must hold the figure.
- page: the number after "PAGE" heading the page the quote is on.
- value: the figure as written in the quote (digits, commas and decimal point; no unit). Leave it "" for a kind with no figure.
- unit: the unit as the page writes it for that figure ("₹ crore", "Rs. in lakhs", "₹ million", "%").
- Use the current year's column, never the previous year's.
- A sentence saying there is none (no default, no dispute, no qualification) is not an item: leave it out.
- If nothing of a kind is stated, return no item for it. {"items": []} is a good answer."""


def ask_text(group: str, doc: dict, ye: date, pages: dict[int, str], name: str = "", symbol: str = "") -> str:
    kinds = "\n".join(f"- {k}: {v[3]}" for k, v in KINDS.items() if v[0] == group)
    body = "\n\n".join(f"=== PAGE {p} ===\n{t}" for p, t in pages.items())
    return (f"COMPANY: {name or symbol} ({symbol}, NSE)\nDOCUMENT: {doc.get('title') or 'Annual report'}, for the year to "
            f"{ye.strftime('%b %Y')}, filed {str(doc.get('filed_at') or '')[:10]}\nKINDS:\n{kinds}\n\nPAGES:\n{body}")


def _default_ask(system: str, text: str) -> str:
    from .... import ai_providers
    return ai_providers.complete(system, text, max_tokens=1500, kind="quick", bulk=True)


def _items(raw) -> list | None:
    if isinstance(raw, dict):
        got = raw
    else:
        try:
            from ....ai_providers import extract_json
            got = extract_json(str(raw or ""))
        except Exception:
            return None
    if not isinstance(got, dict) or not isinstance(got.get("items"), list):
        return None
    return [x for x in got["items"][:MAX_ITEMS] if isinstance(x, dict)]


# ---------- checking one fact ----------
def _basis(text: str) -> str:
    t = text.lower()
    c, s = "consolidated" in t, ("standalone" in t or "separate financial statements" in t)
    return "consolidated" if c and not s else "standalone" if s and not c else ""


def _period(w: tuple[str, float], ye: date, quote: str, before: str, pct: bool, filed: date) -> str:
    """"" when the figure is of the report's own year (see the module's note), else why not."""
    from ....intel import kpi_collect as KC
    per = (ye, "point")
    why = KC.column(w, per, quote, before, pct, filed)
    if why is None:
        return ""
    if not why.startswith("no heading beside it names"):
        return why
    labs = KC.labels(before[-WINDOW:])
    if labs:
        d = labs[-1][0]
        return "" if (d.year, d.month) == (ye.year, ye.month) else f"the heading above it names {d.strftime('%b %Y')}, not the report's year"
    toks = KC.numbers(quote, pct)
    if toks and (KC._equal(toks[0][1], abs(w[1]), toks[0][0]) or KC._equal(abs(w[1]), toks[0][1], w[0])):
        return ""
    return "with no heading, the report's year is the first figure of its row, and this is not it"


def _cwip_place(kind: str, w: tuple[str, float], quote: str) -> str:
    """An ageing schedule's row: under one year, one to two, two to three, more than three, total. "" when the figure is in its column."""
    from ....intel import kpi_collect as KC
    toks = KC.numbers(quote, False)
    hit = [i for i, (shown, v) in enumerate(toks) if KC._equal(v, abs(w[1]), shown) or KC._equal(abs(w[1]), v, w[0])]
    if len(toks) == 5:
        want = 3 if kind == "cwip_over_3y" else 4
        return "" if want in hit else "the figure is not in its column of the ageing schedule"
    if len(toks) == 1 and hit:
        if kind == "cwip_over_3y" and re.search(r"more than (?:3|three) years", quote, re.I):
            return ""
        if kind == "cwip_total" and re.search(r"\btotal\b", quote, re.I):
            return ""
    return "its column in the ageing schedule can't be told"


def check_fact(item: dict, group: str, pages: dict[int, str], ye: date, filed: date, packed: dict | None = None,
               basis_of: dict | None = None, units: dict | None = None) -> tuple[AnnualFact | None, str]:
    """The fact as kept, or None and why it is dropped (see the module's note)."""
    from ....intel import kpi_collect as KC
    kind = str(item.get("kind") or "").strip()
    spec = KINDS.get(kind)
    if spec is None or spec[0] != group:
        return None, f"not a kind this section is read for: {kind[:30]}"
    _g, check, vkind, _ask = spec
    try:
        page = int(item.get("page"))
    except (TypeError, ValueError):
        return None, "no page"
    if page not in pages:
        return None, f"page {page} is not one of the pages read"
    quote = " ".join(str(item.get("quote") or "").split())
    if not quote or len(re.findall(r"[A-Za-z]", quote)) < 3:
        return None, "no quote with words"
    if len(quote) > QUOTE_MAX:
        return None, "its quote is too long to be one sentence or row"
    text = pages[page]
    pk = (packed or {}).get(page) if packed else None
    at = KC.locate(quote, text, pk)
    if at is None:
        return None, f"its quote is not on page {page} word for word"
    before = text[:at[0]]
    where, rx = WORDS[kind]
    earlier = "\n".join(t for p, t in pages.items() if p < page)[-WINDOW * 2:]
    if where == "q" and not re.search(rx, quote, re.I):
        return None, "its quote does not say what it is"
    if where == "near" and not (re.search(rx, quote, re.I) or re.search(rx, before, re.I) or re.search(rx, earlier, re.I)):
        return None, "neither its quote nor the page above it says what it is"
    if where == "under" and not _under(kind, quote, earlier + "\n" + before):
        return None, "it does not stand under its own heading in the auditor's report"
    if kind in NEGATIVE and re.search(NEGATIVE[kind], quote, re.I):
        return None, "its quote says there is none"
    basis = (basis_of or {}).get(page) or _basis(text[:max(at[0], 400)]) or _basis(text)
    raw = item.get("value")
    has_value = raw not in (None, "") and str(raw).strip() not in ("", "-", "–", "nil", "Nil", "NIL")
    if vkind is None or (vkind == "opt_amount" and not has_value):
        return AnnualFact(check=check, kind=kind, quote=quote, page=page, basis=basis), ""
    w = KC.written(raw)
    if w is None:
        return None, f"its value is no number: {str(raw)[:30]}"
    pct = vkind == "share"
    if not any(KC._equal(v, abs(w[1]), shown) or KC._equal(abs(w[1]), v, w[0]) for shown, v in KC.numbers(quote, pct)):
        return None, "the figure is not in its quote"
    if kind in ("cwip_total", "cwip_over_3y"):
        why = _cwip_place(kind, w, quote)
        if why:
            return None, why
    if kind not in ("caro_dues", "caro_default", "caro_loans"):
        why = _period(w, ye, quote, before, pct, filed) if kind not in ("cwip_total", "cwip_over_3y") else _cwip_year(ye, before, earlier)
        if why:
            return None, why
    unit = str(item.get("unit") or "").strip()
    near = text[max(0, at[0] - 6000):at[1] + AFTER]
    v, why = KC.in_unit("pct" if pct else "money", abs(w[1]), unit, near)
    if v is None and not pct and (units or {}).get(basis):           # the statements' unit line of its basis (all notes are in it)
        v, why = KC.in_unit("money", abs(w[1]), unit, (units or {})[basis] + " " + near)
    if v is None:
        return None, why
    if pct and not (0 < v <= 100):
        return None, f"a share of {v:g}% is not a share"
    return AnnualFact(check=check, kind=kind, value=round(v, 4), unit="%" if pct else "₹ crore", stated=f"{w[0]} {unit}".strip()[:60],
                      quote=quote, page=page, basis=basis), ""


def _cwip_year(ye: date, before: str, earlier: str) -> str:
    from ....intel import kpi_collect as KC
    labs = KC.labels((earlier + before)[-WINDOW * 2:])
    if not labs:                    # no date above it: the report's own year is its first schedule (the year before follows it)
        heads = len(re.findall(r"more\s+than\s+(?:3|three)\s+years", earlier + before, re.I))
        return "" if heads <= 1 else "no heading above the ageing schedule names its year, and it is not the first schedule"
    d = labs[-1][0]
    return "" if (d.year, d.month) == (ye.year, ye.month) else f"the ageing schedule above it is of {d.strftime('%b %Y')}, not the report's year"


# ---------- one report ----------
def read(doc: dict, located: dict, ask: Callable | None = None, now: datetime | None = None, take_: Callable[[], bool] | None = None,
         name: str = "", symbol: str = "", only: Iterable[str] | None = None, basis_of: dict | None = None) -> tuple[AnnualReport | None, list[dict], int]:
    """One annual report read (see the module's note): (the report with its facts and its groups' states, the facts dropped with why, the AI
    calls made). None when the document names no year or no link. `only`: the groups to read (the rest are left out of the result)."""
    from ....intel import kpi_collect as KC
    ye = year_end_of(doc)
    url = str(doc.get("link") or doc.get("url") or "")
    try:
        filed = date.fromisoformat(str(doc.get("filed_at") or "")[:10])
    except ValueError:
        return None, [], 0
    if ye is None or not url or ye > filed or (filed - ye).days > 550:
        return None, [], 0
    ask = ask or _default_ask
    take_ = take_ or (lambda: take(now))
    groups = grouped(located)
    want = [g for g in GROUPS if only is None or g in set(only)]
    facts: list[AnnualFact] = []
    sections: list[AnnualSection] = []
    held: list[dict] = []
    calls = 0
    for g in want:
        pages = groups.get(g)
        if not pages:
            sections.append(AnnualSection(section=g, state="not_found", why=f"{GROUP_WORDS[g]} was not found in the annual report",
                                          code="not_found"))
            continue
        sent = _sent(pages)
        if calls >= MAX_CALLS or not take_():
            sections.append(AnnualSection(section=g, state="not_read", why="the day's annual report reads were used up; it is read on a "
                                          "later day", pages=sorted(sent), code="budget"))
            continue
        calls += 1
        try:
            raw = ask(SYSTEM, ask_text(g, doc, ye, sent, name, symbol))
        except Exception as e:
            print("annual report: not read:", symbol, g, type(e).__name__, str(e)[:100])
            sections.append(AnnualSection(section=g, state="not_read", why="the AI read did not answer", pages=sorted(sent), code="ai"))
            continue
        items = _items(raw)
        if items is None:
            sections.append(AnnualSection(section=g, state="not_read", why="the AI's reply could not be read", pages=sorted(sent), code="reply"))
            continue
        packed = {p: KC.compact(t) for p, t in sent.items()}
        kept: list[AnnualFact] = []
        seen = set()
        for it in items:
            fa, why = check_fact(it, g, sent, ye, filed, packed, basis_of, doc.get("units"))
            if fa is None:
                held.append({"group": g, "kind": str(it.get("kind") or "")[:30], "page": it.get("page"), "value": str(it.get("value") or "")[:30],
                             "why": why})
                continue
            key = (fa.kind, fa.quote.lower(), fa.value)
            if key in seen or len(kept) >= MAX_FACTS:
                continue
            seen.add(key)
            kept.append(fa)
        facts += kept
        sections.append(AnnualSection(section=g, state="read", pages=sorted(sent)))
    rep = AnnualReport(title=str(doc.get("title") or "Annual report")[:160], url=url, filed_at=filed.isoformat(), year_end=ye.isoformat(),
                       year_label=ye.strftime("%b %Y"), read_at=(now or datetime.now(timezone.utc)).isoformat(timespec="minutes"),
                       facts=facts, sections=sections)
    return with_hash(rep), held[:HELD_KEPT], calls


def with_hash(rep: AnnualReport) -> AnnualReport:
    from ....theme_engine.contracts import to_json
    body = to_json(rep)
    body.pop("read_at", None)
    body.pop("hash", None)
    return rep.model_copy(update={"hash": hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]})


# ---------- what is kept ----------
def _get(region: str, symbol: str) -> dict | None:
    from .... import computed
    hit = computed.get(KIND, [region, symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def _put(region: str, symbol: str, value: dict) -> bool:
    from .... import computed
    return computed.put(KIND, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


def stored(region: str, symbol: str, get: Callable | None = None) -> AnnualReport | None:
    """The company's kept annual report read, or None (never read, or not readable)."""
    try:
        got = (get or _get)(region, symbol)
        rep = (got or {}).get("report")
        return AnnualReport.model_validate(rep) if isinstance(rep, dict) else None
    except Exception as e:
        print("annual report: kept read not readable:", region, symbol, type(e).__name__, str(e)[:100])
        return None


def held_of(region: str, symbol: str, get: Callable | None = None) -> list[dict]:
    """For Admin: the facts the last read dropped, with why."""
    got = (get or _get)(region, symbol) or {}
    return [h for h in got.get("held") or [] if isinstance(h, dict)]


def _todo(old: AnnualReport | None, url: str) -> list[str] | None:
    """The groups a run reads: all for a report not read yet; for the one kept, those not read for the budget or a failed reply."""
    if old is None or old.url != url:
        return list(GROUPS)
    return [s.section for s in old.sections if s.state == "not_read" and s.code in RETRY]


def due(region: str, symbol: str, doc: dict, get: Callable | None = None) -> bool:
    """Whether `run` would ask anything of this document (builder A's batch asks before it locates the sections)."""
    if region != "IN":
        return False
    url = str(doc.get("link") or doc.get("url") or "")
    return bool(url) and bool(_todo(stored(region, symbol, get), url))


def run(region: str, symbol: str, doc: dict, located: dict, ask: Callable | None = None, now: datetime | None = None,
        take_: Callable[[], bool] | None = None, get: Callable | None = None, put: Callable | None = None, name: str = "",
        basis_of: dict | None = None) -> dict:
    """Read the company's annual report (`doc`: {"title", "filed_at", "url" or "link", "year_end"?}; `located`: builder A's finder's
    {section name: [(page, text)] or [{"page", "text"}]}) and keep it: {"calls", "facts", "held", "why"}. Never raises."""
    out = {"calls": 0, "facts": 0, "held": 0, "why": ""}
    if region != "IN":
        out["why"] = "annual reports are read for Indian companies"
        return out
    try:
        url = str(doc.get("link") or doc.get("url") or "")
        old = stored(region, symbol, get)
        todo = _todo(old, url)
        if not todo:
            out["why"] = "already read"
            return out
        rep, held, calls = read(doc, located, ask, now, take_, name, symbol, todo, basis_of)
        out.update(calls=calls, held=len(held))
        if rep is None:
            out["why"] = "the document names no year or no link"
            return out
        if old is not None and old.url == url:          # the groups read again replace theirs; the others are kept as they were
            again = set(todo)
            rep = rep.model_copy(update={"facts": [f for f in old.facts if KINDS[f.kind][0] not in again] + list(rep.facts),
                                         "sections": sorted([s for s in old.sections if s.section not in again] + list(rep.sections),
                                                            key=lambda s: GROUPS.index(s.section))})
            rep = with_hash(rep)
            held = (held + held_of(region, symbol, get))[:HELD_KEPT]
        out["facts"] = len(rep.facts)
        from ....theme_engine.contracts import to_json
        (put or _put)(region, symbol, {"report": to_json(rep), "held": held})
        return out
    except Exception as e:
        print("annual report: not read:", region, symbol, type(e).__name__, str(e)[:100])
        out["why"] = type(e).__name__
        return out


def attach(model, rep: AnnualReport | None):
    """The model with the annual report read on it (CompanyModel.annual_report), its hash in the model's input hashes so a new read makes a
    new model key; the model as it is when there is none."""
    if rep is None or model.header.region != "IN":
        return model
    h = dict(model.header.input_hashes or {})
    h["annual_report"] = rep.hash or with_hash(rep).hash
    return model.model_copy(update={"annual_report": rep, "header": model.header.model_copy(update={"input_hashes": h})})


# ---------- the idle turn (after builder A's batch: one company whose located report is not read yet) ----------
STATE_KEY = "company:annual:extract"      # {"co": {symbol: {"url", "at", "retry"}}}: what was read, bounded
COMPANIES_MAX = 1500
RETRY_HOURS = 20                          # a report with parts not read (the budget, a failed reply) is tried again after this


def _load() -> dict:
    try:
        v = json.loads(_db().get_setting(STATE_KEY) or "null")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, dict) else {}


def _save(st: dict) -> None:
    _db().set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def candidate(st: dict, located: dict, now: datetime) -> str | None:
    """The next company to read: builder A's located companies (batch state {symbol: {"url", "status", "looked"}}), the latest looked at
    first, whose located report is not the one read, or whose read left parts to try again after RETRY_HOURS."""
    mine = st.get("co") or {}
    rows = sorted(((str(c.get("looked") or ""), s) for s, c in (located or {}).items()
                   if isinstance(c, dict) and c.get("status") in ("located", "current") and c.get("url")), reverse=True)
    for _l, sym in rows:
        had = mine.get(sym) or {}
        if had.get("url") != located[sym]["url"]:
            return sym
        if had.get("retry"):
            try:
                at = datetime.fromisoformat(str(had.get("at")))
            except ValueError:
                return sym
            if at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
            if (now - at).total_seconds() >= RETRY_HOURS * 3600:
                return sym
    return None


def tick_due(now: datetime | None = None) -> bool:
    """Something may be read this turn: today's AI calls are under the day's cap."""
    return used(now) < per_day()


def tick(now: datetime | None = None, ask: Callable | None = None, batch_state: dict | None = None, sections_of: Callable | None = None,
         take_: Callable[[], bool] | None = None, get: Callable | None = None, put: Callable | None = None) -> dict:
    """One idle turn: one company's located annual report read (see `run`): {"annual_read": symbol, "calls", "facts", "why"} or {}.
    Leader only, never on a page view; one document's located sections in memory at a time. Never raises."""
    now = now or datetime.now(timezone.utc)
    try:
        from .... import leader
        if not leader.leading() or not tick_due(now):
            return {}
        from . import batch
        st = _load()
        located = (batch_state if batch_state is not None else batch._load()).get("co") or {}
        sym = candidate(st, located, now)
        if sym is None:
            return {}
        value = (sections_of or (lambda s: batch.stored("IN", s)))(sym)
        doc, secs, basis_of = from_finder(value)
        if not doc.get("url") and not doc.get("link"):
            doc["url"] = located[sym].get("url")
        got = run("IN", sym, doc, secs, ask, now, take_, get, put, basis_of=basis_of)
        rep = stored("IN", sym, get)
        retry = rep is None or any(s.state == "not_read" and s.code in RETRY for s in rep.sections)
        cos = dict(st.get("co") or {})
        cos[sym] = {"url": located[sym]["url"], "at": now.isoformat(timespec="minutes"), "retry": bool(retry and got.get("why") != "already read")}
        st["co"] = dict(sorted(cos.items(), key=lambda kv: str(kv[1].get("at") or ""))[-COMPANIES_MAX:])
        _save(st)
        return {"annual_read": sym, "calls": got.get("calls", 0), "facts": got.get("facts", 0), "why": got.get("why", "")}
    except Exception as e:
        print("annual report: not read this turn:", type(e).__name__, str(e)[:100])
        return {}

