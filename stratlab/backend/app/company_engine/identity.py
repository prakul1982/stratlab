"""A: who the company is (company plan 3.3 "CompanyHeader" and "ThemeLink"): its name, exchange, ISIN and industry, its lens family with
the evidence (family.py), its statements' basis and year end, the dates its figures are of, and the themes it is listed in.

Freshness (K9): the statements and quarters are of the stored inputs; when a results filing is newer than the latest quarter they hold
(the quarter that filing reports: the last fiscal quarter end before its day), or the stored page's annual report is a year past its
table (stock_pages.annual_behind, called), `figures_before` names that filing's day, and the cover says "figures before the <date>
results". `latest_filing_at` is the newest filing of any kind the inputs hold (results days, announcements, red-flag filings).

Theme links: the themes the company is listed in (public_themes.themes_of: the checked companies of a theme page's layers), each counted
there. A published engine model's key and layer id come with the theme engine's own link (phase 2); here the layer id is its name's slug.
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

import re
from datetime import date

from ..theme_engine import hashing
from .contracts import CompanyHeader, DataGap, Quarterly, Statements, ThemeLink
from .figures.long import accounts_in
from .family import FamilyPick, industry_path, norm

VOLATILE = ("captured_at", "slug", "trimmed", "source")    # the capture's own bookkeeping: never part of what a model is built from


def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" else None


def _pf(inputs: dict) -> dict:
    return inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}


def _lp(inputs: dict) -> dict:
    return inputs.get("long_piece") if isinstance(inputs.get("long_piece"), dict) else {}


def input_hashes(inputs: dict) -> dict[str, str]:
    """The content hash of each part of the inputs a model is built from (the capture's own bookkeeping left out)."""
    return {k: hashing.content_hash(v) for k, v in sorted(inputs.items()) if k not in VOLATILE}


def theme_links(inputs: dict) -> list[ThemeLink]:
    out = []
    for t in inputs.get("themes") or []:
        if not isinstance(t, dict) or not t.get("theme"):
            continue
        url = str(t.get("url") or "")
        layer = str(t.get("layer") or "")
        out.append(ThemeLink(theme_id=url.rstrip("/").rsplit("/", 1)[-1] if url else norm(t["theme"]).replace(" ", "_"), name=str(t["theme"]),
                             layer_id=re.sub(r"[^a-z0-9]+", "_", norm(layer)).strip("_")[:40], layer_name=layer,
                             counted=bool(t.get("counted", True)), url=url, model_key=str(t.get("model_key") or "")))
    return out


def results_days(inputs: dict) -> list[str]:
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    r = f.get("results") if isinstance(f.get("results"), dict) else {}
    return sorted({d for d in (_day(x) for x in r.get("past") or []) if d})


def latest_filing(inputs: dict) -> str | None:
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    days = results_days(inputs)
    days += [d for i in (f.get("page") or []) + (f.get("red_flags") or []) if isinstance(i, dict) and (d := _day(i.get("at")))]
    return max(days) if days else None


def quarter_reported(day: str, fye_month: int = 3) -> str:
    """The fiscal quarter end a results filing on `day` reports: the last quarter end (fye_month and every third month from it) before it."""
    from calendar import monthrange
    d = date.fromisoformat(day)
    y, m = d.year, d.month
    for _ in range(13):
        m -= 1
        if m == 0:
            m, y = 12, y - 1
        if (m - fye_month) % 3 == 0:
            return date(y, m, monthrange(y, m)[1]).isoformat()
    return day


def figures_before(inputs: dict, q: Quarterly, fye_month: int) -> str | None:
    """K9: the day of a results filing the stored figures predate, or None when they are of the latest filed results."""
    from .. import stock_pages
    pf = _pf(inputs)
    try:
        if pf and stock_pages.annual_behind(pf):
            return _day(pf.get("annual_filed")) or _day(pf.get("price_at"))
    except Exception as e:                      # a page the check can't read: judged on the quarters alone
        print("company identity: annual_behind:", type(e).__name__, str(e)[:100])
    days = results_days(inputs)
    ends = [x.period_end for x in q.quarters if x.period_end and x.state == "ok"]
    if not days or not ends:
        return None
    last = days[-1]
    return last if max(ends) < quarter_reported(last, fye_month) else None


def header(inputs: dict, fp: FamilyPick, st: Statements, q: Quarterly, built_at: str = "", engine_version: str = "") -> tuple[CompanyHeader, list[DataGap]]:
    from .. import figure_scale, stock_pages
    from ..data_rules import ONE_BASIS_PLAIN
    from ..intel.sec import BELOW_NIL_PLAIN, NO_TOTAL_PLAIN, STATED_APART_PLAIN, TWO_TOTALS_PLAIN
    pf, lp = _pf(inputs), _lp(inputs)
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    named = ((inputs.get("shareholding") or {}).get("named") or {}) if isinstance(inputs.get("shareholding"), dict) else {}
    last_end = st.years[-1].end if st.years else None
    fye = int(last_end[5:7]) if last_end else (3 if region == "IN" else None)
    before = figures_before(inputs, q, fye or 3)
    name = str(pf.get("name") or lp.get("name") or inputs.get("listed_name") or sym)
    if region == "US":                       # R211 ("NEXTERA ENERGY INC", "Delta AIR Lines"): the one caser of US names
        name = stock_pages.proper_name(name, sym) or name
    name = stock_pages.as_written(name) or name          # ov r1 (cover "Aurum Proptech Ltd" over a title on "Aurum PropTech"): one way of writing it in a deck
    unit = str(pf.get("unit") or lp.get("unit") or ("$ million" if region == "US" else "₹ crore"))
    h = CompanyHeader(
        symbol=sym, region=region, name=name, exchange=str(pf.get("exchange") or ""),
        isin=str(named.get("isin") or "") if isinstance(named, dict) else "", industry_path=industry_path(inputs), family=fp.family,
        family_evidence=list(fp.evidence), diversified=fp.diversified, basis=st.basis,
        basis_note=" ".join(x for x in (str(lp.get("basis_note") or pf.get("basis_note") or ""), figure_scale.PLAIN if lp.get("scale_left_out") or pf.get("scale_left_out") else "",
                                    BELOW_NIL_PLAIN if pf.get("sales_below_nil") else "", NO_TOTAL_PLAIN if pf.get("sales_in_part") else "",
                                    TWO_TOTALS_PLAIN if pf.get("sales_two_ways") else "",
                                    STATED_APART_PLAIN if pf.get("stated_apart") else "", ONE_BASIS_PLAIN if lp.get("years_apart") or pf.get("years_apart") else "", "" if stock_pages.is_close(pf) else stock_pages.LAST_TRADE) if x),
        fye_month=fye,
        currency=accounts_in(unit, region, pf.get("currency")), unit=unit,
        figures_before=before, engine_version=engine_version, built_at=built_at, prices_as_of=_day(stock_pages.close_day(pf)),
        figures_as_of=last_end or (st.source.as_of if st.source else None), latest_filing_at=latest_filing(inputs), input_hashes=input_hashes(inputs))
    gaps = [DataGap(section="method", what="listing date and corporate actions (demergers and mergers): not stored yet, so no series is "
                    "broken by one (K10)", why="not_read_yet")]
    if not fp.family:
        gaps.append(DataGap(section="cover", what="the company's industry family (nothing stored places it)", why="not_disclosed"))
    if before:
        gaps.append(DataGap(section="cover", what=f"figures before the {before} results: the stored figures predate that filing",
                            why="not_read_yet"))
    return h, gaps
