"""Release 261: the US companies whose sales, net profit, margins or earnings a share are read otherwise under today's rules (intel/sec.PRINCIPAL_RULE) than under the
rules their stored page was built with. Their filings were set against each other once, the whole US set over (data/us_refigured.json: symbol -> the lines
that change, LINES). Until such a page is built again:
- its changed lines are not shown (withheld), on the page or in anything that reads it: the screens, compare, a theme's figures. A blank is right; an old
  figure we know to be read wrongly is not;
- Release 262 adds the lines of cash flow, capital spending, interest, depreciation and the share count (rule 4). The list is kept by rule, so a page built
  since Release 261 (rule 3) gives up only the lines read otherwise since;
- it is built again when it is opened (stock_pages.fresh), and otherwise ahead of its turn, at most PER_RUN of them a run of the screens' indexer (every half
  hour), within the pages it builds anyway: no more reads of the source than on any other day.
A page of a company not in the list is right as it stands and is never built again by this rule."""
from __future__ import annotations

import functools
import json
import re
from pathlib import Path

PER_RUN = 60
LARGE = 10_000.0                 # $ million: the largest companies go first, then the ones a stored theme counts, then the rest by size
NOTE = "Some figures are being read again from the company's filings and will be back shortly."
AGAIN = "it is being read again from the company's filings and will be back shortly"          # why a withheld figure isn't there, in a sentence of its own
# the letters of the list: the lines of the yearly table, of the quarters, and of the last twelve months
LINES = {"S": "yearly sales", "N": "yearly net profit", "O": "yearly margin", "E": "yearly earnings a share", "s": "quarterly sales", "n": "quarterly net profit",
         "t": "twelve months' sales or margin", "p": "twelve months' net profit or earnings a share",
         "C": "cash from operations", "K": "capital spending", "I": "interest", "D": "depreciation", "m": "the shares its market value counts"}
# what a page holds that is worked out on each: its own keys, those of its years, its growth rates
_PAGE = {"S": ("net_margin", "sales_usd", "opm"), "N": ("roe", "net_margin", "gain_why", "pe", "eps", "profit_usd", "pe_oneoff"), "O": ("opm", "roce", "interest_cover"),
         "E": ("pe", "eps"), "s": ("q", "latest_yoy"), "n": ("q", "latest_yoy"), "t": ("net_margin", "opm"),
         "p": ("profit_ttm", "owners_ttm", "pe", "eps", "roe", "net_margin"), "I": ("interest_cover", "roce"), "m": ("market_cap", "pe", "pb")}
_YEAR = {"S": ("sales", "opm", "capex_pct_sales"), "N": ("profit", "roe", "owners"), "O": ("opm", "op", "dep"), "C": ("cfo",), "K": ("capex_pct_sales",), "I": ("interest",), "D": ("dep", "op")}
_QUARTER = {"s": ("sales", "sales_yoy"), "n": ("profit",)}
_GROWTH = {"S": "sales", "N": "profit"}


@functools.lru_cache(maxsize=8)
def _list(made_with: int = 0) -> dict[str, str]:
    """{symbol: the lines read otherwise by a rule later than `made_with`}."""
    try:
        by_rule = json.loads((Path(__file__).parent / "data" / "us_refigured.json").read_text())
    except (OSError, ValueError):
        return {}
    out: dict[str, str] = {}
    for n, rows in sorted(by_rule.items()):
        if int(n) > made_with:
            for sym, got in rows.items():
                out[sym] = out.get(sym, "") + "".join(a for a in got if a not in out.get(sym, ""))
    return out


def lines(f: dict | None) -> str:
    """The lines of a stored page that today's rules read otherwise; "" for a page built with them, or one they leave as it is."""
    if not isinstance(f, dict) or f.get("region") != "US" or f.get("no_numbers"):          # (a page that says why it has no figures has none to read again)
        return ""
    made = f.get("rev_rule") or 0
    return "" if made >= rule() else _list(made).get(str(f.get("symbol") or "").upper(), "")


def withheld(f: dict | None) -> dict | None:
    """A stored page, or a theme's piece of one, without the lines known to be read otherwise now; `f` itself when none is."""
    got = lines(f)
    if not got or f.get("refigured"):
        return f
    drop = lambda rows, of: [{**y, **{k: None for a in got for k in of.get(a, ()) if k in y}} if isinstance(y, dict) else y for y in rows or []]          # noqa: E731
    out = {**f, **{k: None for a in got for k in _PAGE.get(a, ()) if k in f}, "years": drop(f.get("years"), _YEAR), "refigured": got}
    if f.get("quarters"):
        out["quarters"] = drop(f["quarters"], _QUARTER)
    if isinstance(f.get("growth"), dict):
        out["growth"] = {k: None if any(k.startswith(_GROWTH[a]) for a in got if a in _GROWTH) else v for k, v in f["growth"].items()}
    out["currency_note"] = " ".join(x for x in (_without_old_reasons(f.get("currency_note"), got), NOTE) if x)
    return out


# the reasons a page keeps for a blank of its yearly and quarterly tables (sec.two_totals_note and its like; sec.stated_apart_note): {the letters they speak of: the sentence}
_REASONS = ((re.compile(r"Revenue isn't shown for .*?\.(?= |$)"), "Ss"),
            (re.compile(r"Not shown: [^.]*\. The company's reports give these periods.*?for sure\.(?= |$)"), "SsNnOtp"))


def _without_old_reasons(note: str | None, got: str) -> str:
    """Release 263: a page's note without its reasons for the lines being read again: today's reading may have the figure they say the filings don't give (NatWest's 2025)."""
    said = str(note or "")
    for pattern, of in _REASONS:
        if set(of) & set(got):
            said = pattern.sub("", said)
    return " ".join(said.split())


def again(f: dict | None, key: str) -> bool:
    """Release 263: whether a figure of a page (`key`: market_cap, pe, opm...) is blank because its line is being read again: then that is its reason (AGAIN), never
    that the filings don't have it (Reddit's page said it had "no count of the shares in issue")."""
    f = f or {}
    return f.get(key) is None and any(key in _PAGE.get(a, ()) for a in f.get("refigured") or "")


def read_otherwise(symbol: str, made_with, among: str) -> bool:
    """Whether one of the lines `among` of a US company is read otherwise by a rule later than `made_with`."""
    return bool(set(among) & set(_list(made_with or 0).get(str(symbol or "").upper(), "")))


RULE_KEY = "figures_rule"         # on a theme's dive, a passing build's record, a kept page or deck: the rule its US figures were read with


def rule() -> int:
    from .intel.sec import PRINCIPAL_RULE
    return PRINCIPAL_RULE


def outdated(region: str, made_with, symbols) -> bool:
    """Whether something kept (a theme's dive or page, a passing build, a drawn deck) made from figures of the rule `made_with` counts a company whose sales,
    net profit, earnings a share or cash flow today's rules read otherwise: it isn't shown, not even for the seconds its new one takes to make."""
    return region == "US" and (made_with or 0) < rule() and any(str(s or "").upper() in _list(made_with or 0) for s in symbols)


def symbols_of(dive: dict) -> set[str]:
    """The companies a theme's dive prints figures of."""
    parts = [*(dive.get("layers") or []), *(dive.get("subs") or []), {"companies": (dive.get("sections") or {}).get("leaders") or []}, {"companies": dive.get("companies") or []}]
    return {str(c.get("symbol") or c.get("ticker") or "") for x in parts if isinstance(x, dict) for c in x.get("companies") or [] if isinstance(c, dict)} - {""}


def old_dive(region: str, dive: dict | None) -> bool:
    return region == "US" and isinstance(dive, dict) and (dive.get(RULE_KEY) or 0) < rule() and outdated(region, dive.get(RULE_KEY), symbols_of(dive))


def _in_themes() -> set[str]:
    """The US companies a stored theme counts (their kept pieces, theme_library.FACTS)."""
    try:
        from . import computed
        from .intel.theme_library import FACTS
        return {str(e.get("label") or "").upper() for e in computed.index(FACTS)["entries"].values() if e.get("region") == "US"}
    except Exception as e:
        print("refigured: the themes' companies not read:", type(e).__name__, str(e)[:120])
        return set()


def first(due: dict[str, float], per_run: int = PER_RUN) -> list[str]:
    """The pages of {symbol: market value} to build next: the largest companies, then the ones stored themes count, then the rest, by size."""
    if not due:
        return []
    themed = _in_themes()
    return sorted(due, key=lambda s: (due[s] < LARGE, s not in themed and due[s] < LARGE, -due[s], s))[:per_run]
