"""B: the business read and management (company plan 3.3 "Business" and "Management", pages 2 and 14).

- Business: the stored document read (deepdive.stored: its summary, customers, drivers, the risks it names) and its capex plans, each
  with the document read as its source. AI text is kept as the read stored it (`AiText.ai`), never with a figure added; measures reach the
  model only as quote-checked FigureValues (figures/sector.py), never from here.
- Promises: the stored management report card's targets, each settled the report card's own way (report_card.view, called not copied)
  against the statements' years and quarters, on the capture's day (so a build is the same on every day it is replayed). The view's
  score is dropped here and has no field in the model (plan 9.1): only the rows and their results are kept.
- Changes of officers: the red-flag filings of a director's or key officer's exit, an officer change or an auditor's change, where the
  filing's own words name the role (CFO, company secretary, MD or CEO, independent director, auditor); a filing that names no such role
  stays an event only. Reasons quoted from the letters are phase 3.
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

import re
from datetime import date

from ...theme_engine.contracts import SourceRef
from ..contracts import AiText, Business, CapexPlan, DataGap, Management, ManagementChange, Promise, Quoted

CHANGE_CATEGORIES = ("kmp_resign", "officer_change", "auditor_resign", "8k_5_02", "8k_4_01")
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


def business(inputs: dict) -> tuple[Business, list[DataGap]]:
    read = _read(inputs)
    biz = read.get("business") if isinstance(read.get("business"), dict) else {}
    if not biz:
        return Business(), [DataGap(section="business", what="the read of the company's own documents (business, customers, plans)",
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
    return Business(summary=summary, customers=customers, drivers=drivers, risks_named=[r for r in risks if r.text], capex_plans=capex), gaps


# ---------- the report card's promises ----------
def numbers(inputs: dict, tables: dict | None, lender: bool, fye: int) -> dict:
    """The reported numbers report_card.check settles a promise against (deepdive.numbers' shape): from the long piece's tables when the
    statements are read from one, else from the stored page's years and quarters."""
    region = str(inputs.get("region") or "IN")
    if tables:
        from ... import deepdive
        try:
            return {**deepdive.numbers({**tables, "region": region, "bank": lender}), "fye": fye}
        except Exception as e:                                  # tables the deep dive can't read: settled against the page instead
            print("company business: deepdive.numbers:", type(e).__name__, str(e)[:100])
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    years = [{"year": y.get("year"), "sales": y.get("sales"), "profit": y.get("profit"), "opm": y.get("opm"), "roe": y.get("roe")}
             for y in pf.get("years") or [] if isinstance(y, dict)]
    quarters = [{"quarter": q.get("quarter"), "sales": q.get("sales"), "profit": q.get("profit")} for q in pf.get("quarters") or [] if isinstance(q, dict)]
    return {"years": years, "quarters": quarters, "fye": fye, "bank": lender, "unit": pf.get("unit") or ""}


def _target(r: dict) -> str:
    lo, hi, unit = r.get("low"), r.get("high"), str(r.get("unit") or "")
    if lo is None:
        return ""
    sep = " " if unit and unit not in ("%", "x") else ""
    return f"{lo:g}{sep}{unit}" if hi in (None, lo) else f"{lo:g} to {hi:g}{sep}{unit}"


def promises(inputs: dict, tables: dict | None, lender: bool, fye: int) -> tuple[list[Promise], list[DataGap]]:
    card = inputs.get("report_card") if isinstance(inputs.get("report_card"), dict) else None
    if not card:
        return [], [DataGap(section="management", what="the management report card (targets from the calls and their results)",
                            why="not_read_yet")]
    from ... import report_card
    try:
        today = date.fromisoformat(str(inputs.get("as_of") or "")[:10])
    except ValueError:
        today = None
    v = report_card.view({k: x for k, x in card.items() if k != "score"}, numbers(inputs, tables, lender, fye), today) or {}
    out = []
    for r in v.get("rows") or []:                               # the view's score is never read (plan 9.1)
        if not isinstance(r, dict) or not str(r.get("what") or "").strip():
            continue
        act = r.get("actual")
        out.append(Promise(what=str(r["what"]).strip(), period=str(r.get("period") or ""), target=_target(r),
                           actual="" if act is None else f"{act:g}{'' if str(r.get('unit') or '') in ('%', 'x', '') else ' '}{r.get('unit') or ''}",
                           result=r.get("result") if r.get("result") in ("met", "missed", "pending", "unchecked") else "unchecked",
                           quote=str(r.get("quote") or ""), said_on=_day(r.get("said_at")), source_ref=_src(r.get("source"), "transcript")))
    return out, []


def changes(inputs: dict) -> list[ManagementChange]:
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    out = []
    for i in f.get("red_flags") or []:
        if not isinstance(i, dict) or i.get("category") not in CHANGE_CATEGORIES or not _day(i.get("at")):
            continue
        words = f"{i.get('subject') or ''} {i.get('text') or ''}"
        role = "auditor" if i.get("category") in ("auditor_resign", "8k_4_01") else next((r for r, rx in ROLES if rx.search(words)), None)
        kind = "resigned" if i.get("category") == "auditor_resign" else next((k for k, rx in KINDS if rx.search(words)), None)
        if role is None or kind is None:
            continue                                            # the filing names no such role or change: an event only
        out.append(ManagementChange(date=_day(i["at"]), role=role, kind=kind, url=str(i.get("url") or "")))
    return sorted(out, key=lambda c: (c.date, c.role, c.url), reverse=True)


def management(inputs: dict, tables: dict | None, lender: bool, fye: int) -> tuple[Management, list[DataGap]]:
    ps, gaps = promises(inputs, tables, lender, fye)
    gaps.append(DataGap(section="management", what="the reasons officers gave for leaving, quoted from their letters (phase 3)", why="not_read_yet"))
    return Management(promises=ps, changes=changes(inputs)), gaps
