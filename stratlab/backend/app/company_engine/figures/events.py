"""B: filings and events (company plan 3.3 "Events", page 18): the company's stored filings, each classified by the app's own rules,
and its results days.

- Red-flag filings (redflags.py, kept 400 days: an auditor's resignation, a default, a pledge, a preferential issue, a rating action, an
  officer's exit; US 8-K items 4.01, 4.02 and 5.02): kind "red_flag", the rule's label and severity kept (`severity_rule`).
- The stored page's recent announcements: classified by filings.classify (the timeline's rules, called not copied), kind "filing".
- Results days (results.py's past days and its calendar): kind "results_filed", and the next one as `next_results`.
- Phase 2, the 3-year look-back: the company's announcements kept from the deep dive's own reads (figures/kept.py, "company:filings",
  classified by filings.classify when read): every one that is not routine ("other") is an event, kind "filing", with its category and
  severity; routine ones are only counted. `events_coverage` says the days the kept reads span, the count of each category and of red
  and amber filings, and "not_read_yet" while fewer than LOOKBACK_YEARS are stored (what is stored is still shown).
Events are newest first, one per (date, kind, link). The text is the filing's own subject, never a summary of it."""
from __future__ import annotations

import re
from datetime import date, timedelta

from ...theme_engine.contracts import SourceRef
from ..contracts import CompanyEvent, DataGap, EventsCoverage, NextResults

MAX_EVENTS = 300
LOOKBACK_YEARS = 3
LOOKBACK_DAYS = 365 * LOOKBACK_YEARS + 1
ROUTINE = ("other",)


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
    kinds = {label: (cid, sev) for cid, label, sev, _rx in filings.RULES}
    out = []
    for i in items or []:
        if not isinstance(i, dict) or not _day(i.get("at")):
            continue
        title, name, url = str(i.get("title") or ""), _clean(i.get("name")), str(i.get("url") or "")
        try:
            cid, sev = filings.classify(title, name, url)
        except Exception:
            cid, sev = "other", "info"
        # ov r1: the page keeps a filing as "its kind: its title", the kind read from more of the filing than is stored ("Analyst or investor meeting:
        # Analysts/Institutional Investor Meet/Con. Call Updates", an "Earnings call" by its title alone): that kind stands, and is said by the label
        kind, _, rest = (name or title).partition(": ")
        said = name or title
        if rest.strip() and kind in kinds:
            said, (cid, sev) = rest.strip(), (cid, sev) if cid == "esg_rating" else kinds[kind]
        out.append(CompanyEvent(kind="filing", date=_day(i["at"]), text=said, source=SourceRef(kind="filing", ref=url, as_of=_day(i["at"])),
                                label=labels.get(cid, title or "Filing"), severity_rule=f"filings.classify:{cid}:{sev}"))
    return out


def _sev_of(rule: str) -> tuple[str, str]:
    """(category, severity) from a severity_rule ("filings.classify:<cid>:<sev>", "redflags:<category>:<sev>")."""
    parts = (rule or "").split(":")
    return (parts[1] if len(parts) > 1 else ""), (parts[2] if len(parts) > 2 else "")


def kept_filing_events(piece: dict | None, since: str) -> tuple[list[CompanyEvent], dict[str, int]]:
    """The kept announcements since `since` that are not routine, as events; and the count of every category (routine ones too)."""
    out, counts = [], {}
    for i in (piece or {}).get("rows") or []:
        d = _day((i or {}).get("at")) if isinstance(i, dict) else None
        if not d or d < since:
            continue
        cid, sev = str(i.get("category") or "other"), str(i.get("severity") or "info")
        counts[cid] = counts.get(cid, 0) + 1
        if cid in ROUTINE:
            continue
        url = str(i.get("url") or "")
        out.append(CompanyEvent(kind="filing", date=d, text=_clean(i.get("subject")) or str(i.get("label") or "Filing"),
                                source=SourceRef(kind="filing", ref=url, as_of=d), label=str(i.get("label") or "Filing"),
                                severity_rule=f"filings.classify:{cid}:{sev}", category=cid, severity=sev))
    return out, counts


def coverage(piece: dict | None, as_of: str, counts: dict[str, int], events: list[CompanyEvent]) -> EventsCoverage:
    since, until = (piece or {}).get("covered_since"), (piece or {}).get("covered_until")
    if not since:
        return EventsCoverage(state="not_read_yet", counts=counts, want_years=LOOKBACK_YEARS,
                              source="the company's announcements are not kept yet (kept when its deep dive is opened)")
    years = round((date.fromisoformat(min(until or as_of, as_of)) - date.fromisoformat(since)).days / 365.25, 2)
    want = (date.fromisoformat(as_of) - timedelta(days=LOOKBACK_DAYS - 1)).isoformat()
    return EventsCoverage(state="ok" if since <= want else "not_read_yet", since=since, until=until, years=years, want_years=LOOKBACK_YEARS,
                          counts=dict(sorted(counts.items())), red=sum(1 for e in events if e.severity == "red"),
                          amber=sum(1 for e in events if e.severity == "amber"),
                          source="the company's announcements on the exchange, kept from its deep dive's reads")


def results_events(results: dict | None, region: str, symbol: str) -> tuple[list[CompanyEvent], NextResults | None]:
    r = results if isinstance(results, dict) else {}
    out = [CompanyEvent(kind="results_filed", date=d, text="Results filed", source=SourceRef(kind="results", ref=f"{region}:{symbol}", as_of=d),
                        label="Results", severity_rule="results:past", category="results", severity="info")
           for d in (_day(x) for x in r.get("past") or []) if d]
    cal = r.get("calendar") if isinstance(r.get("calendar"), dict) else {}
    nxt = cal.get("next") if isinstance(cal.get("next"), dict) else None
    nr = NextResults(date=_day(nxt.get("date")), purpose=str(nxt.get("purpose") or "")) if nxt and _day(nxt.get("date")) else None
    return out, nr


def one_each(lists: list[list[CompanyEvent]]) -> list[CompanyEvent]:
    """ov r1 (ITC, 2 Nov 2026: one filing on a merger listed as a red flag and again as the page's, and both counted in "108 filings classified"):
    a filing is one event whichever stored lists hold it. The same day and link, or with a link missing the same day and title, is the same filing;
    the first list that has it names it, and a later one lends its title where the first one's names no subject."""
    out: list[CompanyEvent] = []
    by_link: dict[tuple, int] = {}
    by_text: dict[tuple, list[int]] = {}
    for evs in lists:
        for e in evs:
            ref = e.source.ref if e.source else ""
            words = (e.date, " ".join(re.findall(r"[a-z0-9]+", e.text.lower())))
            at = by_link.get((e.date, ref)) if ref else None
            if at is None:
                at = next((j for j in by_text.get(words, []) if not ref or not (out[j].source and out[j].source.ref) or out[j].source.ref == ref), None)
            if at is not None:
                was = out[at]
                if was.text.lower() in NO_SUBJECT and e.text.lower() not in NO_SUBJECT:
                    out[at] = was.model_copy(update={"text": e.text})
                if ref and not (was.source and was.source.ref):
                    out[at] = out[at].model_copy(update={"source": e.source})
                    by_link[(e.date, ref)] = at
                continue
            out.append(e)
            by_text.setdefault(words, []).append(len(out) - 1)
            if ref:
                by_link[(e.date, ref)] = len(out) - 1
    return out


NO_SUBJECT = frozenset({"", "general", "updates", "general updates", "others", "other", "filing"})


def events(inputs: dict) -> tuple[list[CompanyEvent], NextResults | None, list[DataGap]]:
    evs, nxt, gaps, _cov = look_back(inputs)
    return evs, nxt, gaps


def look_back(inputs: dict) -> tuple[list[CompanyEvent], NextResults | None, list[DataGap], EventsCoverage]:
    """The company's events over LOOKBACK_YEARS (newest first, at most MAX_EVENTS), its next results, the gaps and the look-back's
    coverage (see the module's note)."""
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    as_of = _day(inputs.get("as_of")) or date.today().isoformat()
    since = (date.fromisoformat(as_of) - timedelta(days=LOOKBACK_DAYS)).isoformat()
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    piece = ((inputs.get("kept") or {}).get("filings")) if isinstance(inputs.get("kept"), dict) else None
    piece = piece if isinstance(piece, dict) else None
    res, nxt = results_events(f.get("results"), region, sym)
    kept, counts = kept_filing_events(piece, since)
    evs = one_each([red_flag_events(f.get("red_flags")), res, page_filing_events(f.get("page")), kept])
    out = []
    for e in sorted(evs, key=lambda e: (e.date or "", e.kind, e.source.ref if e.source else "", e.text), reverse=True):
        if not e.category:
            cid, sev = _sev_of(e.severity_rule)
            e = e.model_copy(update={"category": cid, "severity": sev})
        out.append(e)
    out = out[:MAX_EVENTS]
    cov = coverage(piece, as_of, counts, [e for e in out if e.date and e.date >= since])
    gaps = []
    if cov.state != "ok":
        gaps.append(DataGap(section="events", what=f"a {LOOKBACK_YEARS}-year look-back of the company's announcements: "
                            + (f"kept from {cov.since} only" if cov.since else "not kept yet (kept from its deep dive's reads)")
                            + "; the market's stored red-flag filings cover about a year", why="not_read_yet"))
    if nxt is None:
        gaps.append(DataGap(section="events", what="the next results date (none announced in the weeks the results calendar covers; an expected date on the company's page is an estimate)", why="not_disclosed"))
    return out, nxt, gaps, cov
