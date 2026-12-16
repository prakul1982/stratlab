"""B: filings and events (company plan 3.3 "Events", page 18): the company's stored filings, each classified by the app's own rules,
and its results days.

- Red-flag filings (redflags.py, kept 400 days: an auditor's resignation, a default, a pledge, a preferential issue, a rating action, an
  officer's exit; US 8-K items 4.01, 4.02 and 5.02): kind "red_flag", the rule's label and severity kept (`severity_rule`).
- The stored page's recent announcements: classified by filings.classify (the timeline's rules, called not copied), kind "filing".
- Results days (results.py's past days and its calendar): kind "results_filed", and the next one as `next_results`.
Events are newest first, one per (date, kind, link). The text is the filing's own subject, never a summary of it. A 3-year look-back of
announcements is phase 2."""
from __future__ import annotations

from ...theme_engine.contracts import SourceRef
from ..contracts import CompanyEvent, DataGap, NextResults

MAX_EVENTS = 120


def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" else None


def _clean(text) -> str:
    return str(text or "").strip().strip("'\"‘’“”").strip()


def red_flag_events(items) -> list[CompanyEvent]:
    out = []
    for i in items or []:
        if not isinstance(i, dict) or not _day(i.get("at")):
            continue
        out.append(CompanyEvent(kind="red_flag", date=_day(i["at"]), text=_clean(i.get("subject") or i.get("label")),
                                source=SourceRef(kind="filing", ref=str(i.get("url") or ""), as_of=_day(i["at"])),
                                label=str(i.get("label") or ""), severity_rule=f"redflags:{i.get('category') or ''}:{i.get('severity') or ''}"))
    return out


def page_filing_events(items) -> list[CompanyEvent]:
    from ...intel import filings
    labels = {cid: label for cid, label, _sev, _rx in filings.RULES}
    out = []
    for i in items or []:
        if not isinstance(i, dict) or not _day(i.get("at")):
            continue
        title, name, url = str(i.get("title") or ""), _clean(i.get("name")), str(i.get("url") or "")
        try:
            cid, sev = filings.classify(title, name, url)
        except Exception:
            cid, sev = "other", "info"
        out.append(CompanyEvent(kind="filing", date=_day(i["at"]), text=name or title, source=SourceRef(kind="filing", ref=url, as_of=_day(i["at"])),
                                label=labels.get(cid, title or "Filing"), severity_rule=f"filings.classify:{cid}:{sev}"))
    return out


def results_events(results: dict | None, region: str, symbol: str) -> tuple[list[CompanyEvent], NextResults | None]:
    r = results if isinstance(results, dict) else {}
    out = [CompanyEvent(kind="results_filed", date=d, text="Results filed", source=SourceRef(kind="results", ref=f"{region}:{symbol}", as_of=d),
                        label="Results", severity_rule="results:past")
           for d in (_day(x) for x in r.get("past") or []) if d]
    cal = r.get("calendar") if isinstance(r.get("calendar"), dict) else {}
    nxt = cal.get("next") if isinstance(cal.get("next"), dict) else None
    nr = NextResults(date=_day(nxt.get("date")), purpose=str(nxt.get("purpose") or "")) if nxt and _day(nxt.get("date")) else None
    return out, nr


def events(inputs: dict) -> tuple[list[CompanyEvent], NextResults | None, list[DataGap]]:
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    res, nxt = results_events(f.get("results"), region, sym)
    evs = red_flag_events(f.get("red_flags")) + page_filing_events(f.get("page")) + res
    seen, out = set(), []
    for e in sorted(evs, key=lambda e: (e.date or "", e.kind, e.source.ref if e.source else "", e.text), reverse=True):
        k = (e.date, e.kind, e.source.ref if e.source else "", e.text)
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    gaps = [DataGap(section="events", what="a 3-year look-back of the company's announcements (phase 2); the stored filings cover about "
                    "a year", why="not_read_yet")]
    if nxt is None:
        gaps.append(DataGap(section="events", what="the next results date (not on the results calendar yet)", why="not_disclosed"))
    return out[:MAX_EVENTS], nxt, gaps
