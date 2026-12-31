"""B: the business read and management (company plan 3.3 "Business" and "Management", pages 2 and 14).

- Business: the stored document read (deepdive.stored: its summary, customers, drivers, the risks it names) and its capex plans, each
  with the document read as its source. AI text is kept as the read stored it (`AiText.ai`), never with a figure added; measures reach the
  model only as quote-checked FigureValues (figures/sector.py), never from here.
- Promises: the stored management report card's targets, each settled the report card's own way (report_card.view, called not copied)
  against the statements' years and quarters, on the capture's day (so a build is the same on every day it is replayed). The view's
  score is dropped here and has no field in the model (plan 9.1): only the rows and their results are kept.
- Changes of officers: the red-flag filings of a director's or key officer's exit, an officer change or an auditor's change, where the
  filing's own words name the role (CFO, company secretary, MD or CEO, independent director, auditor); a filing that names no such role
  stays an event only. Phase 3: also the company's own announcements kept from its deep dive's reads (3 years, figures/kept.py, which
  keeps the exchange's summary of these filings), one change per filing; who left (as filed) and the reason the filing gives, quoted
  in its own words (`reason_quote`, REASONS: "due to ...", "on account of ...", "reason for resignation: ...", "to pursue ..."), else
  `reason_state` "not_read" (the summary gives none; the letter is not read); an appointment or a term that ended files no reason
  ("not_filed"). `changes_coverage` says the days looked over (3 years wanted, CHANGES_YEARS).
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

import re
from datetime import date

from ...theme_engine.contracts import SourceRef
from .long import accounts_in
from ..contracts import AiText, Business, CapexPlan, ChangesCoverage, DataGap, Management, ManagementChange, Promise, Quoted

CHANGE_CATEGORIES = ("kmp_resign", "officer_change", "auditor_resign", "8k_5_02", "8k_4_01", "resign_unnamed")
CHANGES_YEARS = 3
RED_FLAG_DAYS = 400                     # redflags.KEEP_DAYS
REASON_MAX = 240
# the reason a filing gives for an exit, in its own words (the first that matches; the quote is the clause as filed)
REASONS = (re.compile(r"\breasons?\s*(?:for|of)\s+(?:the\s+|his\s+|her\s+)?(?:resignation|cessation|change|exit|leaving)\s*(?:is|are|was|were|being|:|-|–)?\s*:?\s*"
                      r"([^.;|]{3,220})", re.I),
           re.compile(r"\b(?:due to|owing to|on account of|because of|citing|in view of)\s+([^.;|]{3,220})", re.I),
           re.compile(r"\b(?:to pursue|in order to pursue|to take up|to explore)\s+([^.;|]{3,220})", re.I))
WHO = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Shri|Smt|CA|CS)\.?\s+((?:[A-Z][A-Za-z.\-']*\s?){1,5})")
ROLES = (("auditor", re.compile(r"\bauditors?\b", re.I)),
         ("CFO", re.compile(r"chief financial officer|\bCFO\b", re.I)),
         ("CS", re.compile(r"company secretary|compliance officer", re.I)),
         ("independent director", re.compile(r"independent director", re.I)),
         ("CEO/MD", re.compile(r"managing director|chief executive|\bCEO\b|\bMD\b", re.I)))
KINDS = (("term_ended", re.compile(r"cessation|completion of (?:his|her|the) (?:term|tenure)|term (?:ends|ended|expir)", re.I)),
         ("resigned", re.compile(r"resign|relinquish|step(?:ped|s)? down|departure", re.I)),
         ("appointed", re.compile(r"appoint|election|elected", re.I)))


def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" else None


def _src(s: dict | None, kind: str = "document_read") -> SourceRef | None:
    if not isinstance(s, dict):
        return None
    return SourceRef(kind=kind, ref=str(s.get("url") or s.get("title") or ""), as_of=_day(s.get("at")))


def _read(inputs: dict) -> dict:
    b = inputs.get("business") if isinstance(inputs.get("business"), dict) else {}
    return b.get("read") if isinstance(b.get("read"), dict) else {}


def _entry(inputs: dict) -> Quoted | None:
    """The opening of its kept encyclopedia entry (company_entries), its address with it; None without either."""
    e = inputs.get("entry") if isinstance(inputs.get("entry"), dict) else {}
    text = " ".join(str(e.get("extract") or "").split())
    return Quoted(text=text, source_ref=SourceRef(kind="encyclopedia", ref=str(e["url"]))) if text and e.get("url") else None


def business(inputs: dict) -> tuple[Business, list[DataGap]]:
    read = _read(inputs)
    biz = read.get("business") if isinstance(read.get("business"), dict) else {}
    if not biz:
        return Business(entry=_entry(inputs)), [DataGap(section="business", what="the read of the company's own documents (business, customers, plans)",
                                    why="not_read_yet")]
    sources = [s for s in biz.get("sources") or [] if isinstance(s, dict)]
    first = _src(sources[0]) if sources else SourceRef(kind="document_read", ref=f"{inputs.get('region')}:{inputs.get('symbol')}",
                                                        as_of=_day(read.get("at")))
    summary = AiText(text=str(biz["summary"]).strip(), source_ref=first) if str(biz.get("summary") or "").strip() else None
    cust = biz.get("customers")
    customers = [Quoted(text=str(c).strip(), source_ref=first) for c in (cust if isinstance(cust, list) else [cust]) if str(c or "").strip()]
    drivers = [str(x).strip() for x in biz.get("drivers") or [] if str(x or "").strip()]
    risks = [Quoted(text=str(x).strip(), source_ref=first) if not isinstance(x, dict)
             else Quoted(text=str(x.get("text") or x.get("what") or "").strip(), quote=str(x.get("quote") or ""), source_ref=_src(x.get("source")) or first)
             for x in biz.get("risks") or [] if x]
    plans = read.get("plans") if isinstance(read.get("plans"), dict) else {}
    capex = [CapexPlan(what=str(p.get("what") or p.get("statement") or "").strip(), timeline=str(p.get("timeline") or p.get("when") or ""),
                       status=str(p.get("status") or ""), quote=str(p.get("quote") or ""), source_ref=_src(p.get("source")) or first)
             for p in plans.get("capex") or [] if isinstance(p, dict) and (p.get("what") or p.get("statement"))]
    gaps = [] if capex else [DataGap(section="business", what="capex plans (none stated in the documents read)", why="not_disclosed")]
    return Business(summary=summary, customers=customers, drivers=drivers, risks_named=[r for r in risks if r.text], capex_plans=capex,
                    entry=_entry(inputs)), gaps


# ---------- the report card's promises ----------
def numbers(inputs: dict, tables: dict | None, lender: bool, fye: int, roe: dict | None = None) -> dict:
    """The reported numbers report_card.check settles a promise against (deepdive.numbers' shape): from the long piece's tables when the
    statements are read from one, else from the stored page's years and quarters. `roe`: the model's own return on equity by year, which every page of
    the deck prints (ov r1, Bajaj Finance: a promise settled at 18.4% beside 18.1% everywhere else, its page stored before the owners' profit was)."""
    got = _numbers(inputs, tables, lender, fye)
    if roe:
        got["years"] = [{**y, "roe": roe.get(str(y.get("year")), y.get("roe"))} for y in got.get("years") or []]
    return got


def _numbers(inputs: dict, tables: dict | None, lender: bool, fye: int) -> dict:
    region = str(inputs.get("region") or "IN")
    if tables:
        from ... import deepdive
        # R212 (the live UNH deck: "450000 to 455000 crore" for a revenue outlook of $450 to $455 billion): the ten years' tables don't say their
        # unit, and deepdive.numbers reads none as rupees: the page's own unit, else the market's
        pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
        unit = tables.get("unit") or pf.get("unit") or ("$ million" if region == "US" else "₹ crore")
        try:
            return {**deepdive.numbers({**tables, "region": region, "bank": lender, "unit": unit}), "fye": fye, "names": _names(inputs)}
        except Exception as e:                                  # tables the deep dive can't read: settled against the page instead
            print("company business: deepdive.numbers:", type(e).__name__, str(e)[:100])
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    from ... import report_card
    years = [report_card.kept_year(y, region == "US") for y in pf.get("years") or [] if isinstance(y, dict)]
    quarters = [{"quarter": q.get("quarter"), "sales": q.get("sales"), "profit": q.get("profit")} for q in pf.get("quarters") or [] if isinstance(q, dict)]
    return {"years": years, "quarters": quarters, "fye": fye, "bank": lender, "unit": pf.get("unit") or "", "names": _names(inputs)}


def _names(inputs: dict) -> list[str]:
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    return [str(x) for x in (inputs.get("symbol"), inputs.get("name"), pf.get("name"), pf.get("symbol")) if x]


def _money(v: float) -> str:
    """Dollars in millions as the deck writes them: "$5.5 bn", "$800 mn"."""
    return f"{'−' if v < 0 else ''}${abs(v) / 1000:,.1f} bn" if abs(v) >= 1000 else f"{'−' if v < 0 else ''}${abs(v):,.0f} mn"


def _amount(v: float, unit: str, dollars: bool) -> str:
    if unit == "million" and dollars:
        return _money(v)
    return f"{'₹' if unit == 'crore' else ''}{_n(v)}{'' if unit in ('%', 'x', '') else ' '}{unit}"


def _n(v: float) -> str:
    """A plain figure: 2,000 with its commas, 1.5 as it is."""
    return f"{v:,.0f}" if float(v).is_integer() and abs(v) >= 1_000 else f"{v:g}"


def _target(r: dict, dollars: bool = False) -> str:
    lo, hi, unit = r.get("low"), r.get("high"), str(r.get("unit") or "")
    if lo is None:
        return ""
    if unit == "million" and dollars:                           # R211: a US company's money in dollars ("5000 to 5500 crore" on Deere's deck)
        return _money(lo) if hi in (None, lo) else f"{_money(lo)} to {_money(hi)}"
    from ...report_card import in_dollars
    if in_dollars(r):                                            # ov r1: a dollar amount named by a company that files in rupees says so ("$100 mn")
        return _target(r, True)
    from ...report_card import _DOLLARS, a_unit
    each = a_unit(r) if not unit else ""                         # ov r1: "₹500 a ton", never "500 crore" nor a bare 500
    sign = "₹" if unit == "crore" else ("$" if dollars or _DOLLARS.search(str(r.get("what") or "")) else "₹") if each else ""
    unit = f"a {each}" if each else unit
    sep = " " if unit and unit not in ("%", "x") else ""
    return f"{sign}{_n(lo)}{sep}{unit}" if hi in (None, lo) else f"{sign}{_n(lo)} to {_n(hi)}{sep}{unit}"


def per_share(r: dict) -> bool:
    """R211: an outlook for each share kept as an amount of the company's; R212: the rule is the report card's own (a growth in it stays a percentage)."""
    from ... import report_card
    return report_card.per_share(r) and str(r.get("unit") or "") in ("million", "crore")


def _each(r: dict, dollars: bool, other: str = "") -> str:
    """`other`: the currency of a company that files in neither dollars nor rupees."""
    lo, hi, c = r["low"], r.get("high"), "$" if dollars else other + " " if other else "₹"
    return f"{c}{lo:,.2f} a share" if hi in (None, lo) else f"{c}{lo:,.2f} to {c}{hi:,.2f} a share"


def promises(inputs: dict, tables: dict | None, lender: bool, fye: int, roe: dict | None = None) -> tuple[list[Promise], list[DataGap]]:
    card = inputs.get("report_card") if isinstance(inputs.get("report_card"), dict) else None
    if not card:
        return [], [DataGap(section="management", what="the management report card (targets from the calls and their results)",
                            why="not_read_yet")]
    from ... import report_card
    try:
        today = date.fromisoformat(str(inputs.get("as_of") or "")[:10])
    except ValueError:
        today = None
    v = report_card.view({k: x for k, x in card.items() if k != "score"}, numbers(inputs, tables, lender, fye, roe), today) or {}
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    region = str(inputs.get("region") or "IN")
    cur = accounts_in(pf.get("unit"), region, pf.get("currency") if region == "US" else None)
    dollars, other = cur == "USD", "" if cur in ("USD", "INR") else cur
    out = []
    for r in v.get("rows") or []:                               # the view's score is never read (plan 9.1)
        if not isinstance(r, dict) or not str(r.get("what") or "").strip():
            continue
        if not str(r.get("unit") or "") and (named := report_card.counted_in(r)):          # ov r1: a plain number says what it counts
            r = {**r, "unit": named}
        act = r.get("actual")
        if per_share(r):
            done = r.get("result") in ("met", "missed") and act is not None      # R212: settled by the company's own later words ("$3.71 per share")
            out.append(Promise(what=str(r["what"]).strip(), period=str(r.get("period") or ""), target=_each(r, dollars, other),
                               actual=_each({"low": act}, dollars, other) if done else "", result=r["result"] if done else "unchecked",
                               quote=str(r.get("quote") or ""), said_on=_day(r.get("said_at")), source_ref=_src(r.get("source"), "transcript")))
            continue
        out.append(Promise(what=str(r["what"]).strip(), period=str(r.get("period") or ""), target=_target(r, dollars),
                           actual="" if act is None else _amount(act, str(r.get("unit") or ""), dollars)
                           + (", worked out" if str(r.get("measured") or "").startswith("Worked out") else ""),
                           result=r.get("result") if r.get("result") in ("met", "missed", "pending", "unchecked") else "unchecked",
                           near=r.get("result") == "met" and isinstance(act, (int, float)) and isinstance(r.get("low"), (int, float)) and act < r["low"],
                           quote=str(r.get("quote") or ""), said_on=_day(r.get("said_at")), source_ref=_src(r.get("source"), "transcript")))
    return out, []


def reason_of(text: str) -> str | None:
    """The reason an exit filing gives, as the clause it is filed in (verbatim, at most REASON_MAX characters), or None."""
    t = " ".join(str(text or "").split())
    for rx in REASONS:
        m = rx.search(t)
        if m:
            q = t[m.start():m.end()].strip(" ,:-–")
            return q[:REASON_MAX].rstrip() if len(q) > 3 else None
    return None


def _change(i: dict, source_kind: str) -> ManagementChange | None:
    words = f"{i.get('subject') or ''} {i.get('text') or ''}"
    role = "auditor" if i.get("category") in ("auditor_resign", "8k_4_01") else next((r for r, rx in ROLES if rx.search(words)), None)
    kind = "resigned" if i.get("category") == "auditor_resign" else next((k for k, rx in KINDS if rx.search(words)), None)
    if role is None or kind is None:
        return None                                             # the filing names no such role or change: an event only
    text = str(i.get("text") or "")
    reason = reason_of(text) if kind == "resigned" else None
    who = WHO.search(text)
    name = re.split(r"\s+(?:Chief|Company|Independent|Non|Executive|Director|Managing|Whole|Joint|CFO|CEO|CS|MD|KMP|Statutory|Auditor)\b",
                    " ".join(who.group(1).split()))[0].rstrip(".,") if who else ""
    return ManagementChange(date=_day(i["at"]), role=role, kind=kind, url=str(i.get("url") or ""), reason_quote=reason, who=name, subject=str(i.get("subject") or "")[:200],
                            reason_state=("ok" if reason else "not_read") if kind == "resigned" else "not_filed", source_kind=source_kind)


def changes(inputs: dict) -> list[ManagementChange]:
    """The officers' changes from the market's red-flag filings and the company's kept announcements, one a filing (see the module's
    note), newest first."""
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    kept = inputs.get("kept") if isinstance(inputs.get("kept"), dict) else {}
    piece = kept.get("filings") if isinstance(kept.get("filings"), dict) else {}
    out: dict[tuple, ManagementChange] = {}
    for source_kind, items in (("red_flag", f.get("red_flags")), ("filing", piece.get("rows"))):
        for i in items or []:
            if not isinstance(i, dict) or i.get("category") not in CHANGE_CATEGORIES or not _day(i.get("at")):
                continue
            c = _change(i, source_kind)
            if c is None:
                continue
            k = (c.date, c.url) if c.url else (c.date, c.role, c.kind, c.who)
            have = out.get(k)
            if have is None or (have.reason_quote is None and c.reason_quote):     # the same filing: the copy that quotes a reason
                out[k] = c
    return sorted(out.values(), key=lambda c: (c.date, c.role, c.url), reverse=True)


def changes_coverage(inputs: dict, found: list[ManagementChange]) -> ChangesCoverage:
    as_of = _day(inputs.get("as_of")) or date.today().isoformat()
    kept = inputs.get("kept") if isinstance(inputs.get("kept"), dict) else {}
    piece = kept.get("filings") if isinstance(kept.get("filings"), dict) else {}
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    starts = [d for d in (_day(piece.get("covered_since")),
                          (date.fromordinal(date.fromisoformat(as_of).toordinal() - RED_FLAG_DAYS).isoformat()
                           if isinstance(f.get("red_flags"), list) else None)) if d]
    since = min(starts) if starts else None
    until = _day(piece.get("covered_until")) or (as_of if since else None)
    years = round((date.fromisoformat(min(until, as_of)) - date.fromisoformat(since)).days / 365.25, 2) if since and until else 0.0
    res = [c for c in found if c.kind == "resigned"]
    return ChangesCoverage(state="ok" if years >= CHANGES_YEARS - 0.02 else "not_read", since=since, until=until, years=years,
                           resignations=len(res), reasons_quoted=sum(1 for c in res if c.reason_state == "ok"),
                           reasons_not_read=sum(1 for c in res if c.reason_state == "not_read"),
                           source="the company's announcements kept from its deep dive's reads, and the market's stored red-flag filings")


def management(inputs: dict, tables: dict | None, lender: bool, fye: int) -> tuple[Management, list[DataGap]]:
    m, _cov, gaps = management_and_coverage(inputs, tables, lender, fye)
    return m, gaps


def management_and_coverage(inputs: dict, tables: dict | None, lender: bool, fye: int, roe: dict | None = None
                            ) -> tuple[Management, ChangesCoverage, list[DataGap]]:
    ps, gaps = promises(inputs, tables, lender, fye, roe)
    ch = changes(inputs)
    cov = changes_coverage(inputs, ch)
    if cov.state != "ok":
        gaps.append(DataGap(section="management", what=f"officers' exits over {CHANGES_YEARS} years (" + (
            f"the filings stored cover {cov.years:g} years)" if cov.since else "no filings stored)"), why="not_read_yet"))
    if cov.reasons_not_read:
        gaps.append(DataGap(section="management", what=f"the reason {cov.reasons_not_read} officer{'s' if cov.reasons_not_read != 1 else ''} "
                            "gave for leaving: the filing's summary gives none and the letter is not read", why="not_read_yet"))
    return Management(promises=ps, changes=ch), cov, gaps
