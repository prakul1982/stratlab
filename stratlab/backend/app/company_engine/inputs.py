"""cdeck0 (company plan phase 0, sections 6.1 and 8): for the site's owner only, every stored input one company's deck will be built from, so
the golden set (tests/golden_company/<slug>/inputs.json.gz, tools/company_capture.py) can replay a company offline with no AI and no outside
read.

GET /admin/company-engine/inputs/{region}/{symbol}

Read-only, as app/golden_inputs.py is for a theme: nothing is built, asked of the AI or read from a source; each part is what the server
already holds, and a part that is not stored is null (a data gap, never a zero, never a read to fill it). The parts:
- page_facts: the stored public page's facts (stock_pages: 5 years, the kept quarters, the Ratios table's working-capital rows, lender
  figures, price, market value, filings), and its quarters on their own (`quarters`);
- long: the long history (the whole Screener page, both bases picked as the app picks them: every year of the P&L, balance sheet, cash
  flow and Ratios tables, the shareholding table, 13 quarters) as the server holds it in memory from its last read (Screener.kept; null
  when not held now), and `long_piece`, the stored long piece of plan 3.4 (kind "company:long", null until phase 1 keeps it);
- shareholding: the shareholding table by category (the long page's), and the named 1% holders by quarter (shareholders.py, stored);
- deals: the market's stored deal days that name the company (deals.py, insider, SAST, bulk and block), and its latest open-market buy;
- report_card: the stored management report card (report_card.py; its score is never kept: the view works it out and it is never
  printed, plan 9.1);
- business: the stored document read (deepdive.stored: business, plans, measures) and its segments (`segments`), and the sector figures
  collector's stored figures (`kpi_collect`);
- filings: the classified red-flag filings stored for the company (redflags, 400 days), the indexed documents' list (doc_store: their
  details, never their text) and the results calendar's next and past days with their stored price moves;
- sector_metrics: the stored filed sector figures (banks', insurers', a US filer's);
- prices: the daily closes the server's candle cache holds (null when none);
- peers: the peers' identities (symbol, name) and the peer set's basis from the stored index, and the themes the company is listed in (public_themes);
- kept (phase 2, additive): what the deep dive read anyway and figures/kept.py kept for the deck: the company's insider-trading
  disclosures over 24 months ("trades"), its classified announcements over 3 years ("filings"), its month-end and daily closes
  ("closes") and the market index's ("index": {code, name, closes}), each with the days its reads covered;
- filed (phase 3, additive): the company's results filings with the exchange in XBRL as figures/results_xbrl.py keeps them (kind
  "company:filed": the quarters on both bases, segments, the auditor's opinion and the half-years' related-party lines), null until the
  idle turn has read them. The named holders' quarters (shareholding.named) now carry the promoter pledge ("pl", "pv");
- stakes (rel215, additive, India): the listed companies whose stored shareholding patterns name this company, its stake in each and each
  one's market value from the stored index (figures/stakes.py);
- rating_reads (phase 3 follow-up, additive): the quote-checked reads of the company's rating letters ({url: read}), null when none.

The answer is bounded (MAX_BYTES of JSON): long lists are cut to their newest LIST_MAX items, and the largest optional parts are dropped in
TRIM order until it fits, each cut named in `trimmed`."""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends

from ..admin import admin_profile
from ..responses import err, ok

router = APIRouter(tags=["admin"])

SCHEMA = "company-inputs/1"
REGIONS = ("IN", "US")
SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9&\-_.]{0,19}$")
MAX_BYTES = 4_000_000                   # the answer's JSON; the capture's gzip limit (1.5 MB) is the tool's
LIST_MAX = {"filings.documents": 200, "filings.red_flags": 200, "deals.items": 300, "prices.bars": 400, "peers.members": 30}
TRIM = (("prices", "bars"), ("filings", "documents"), ("business", "read"), ("long", "page"), ("deals", "items"), ("kept", "filings"))
DEAL_DAYS = 400                         # the stored deal days read (deals.py keeps KEEP_DAYS; the whole window is asked, what is stored answers)
FLAG_DAYS = 400                         # redflags.KEEP_DAYS


def _quiet(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:                      # a stored value that can't be read is a gap in the capture, never a failed capture
        print("company inputs: not read:", getattr(fn, "__name__", "?"), type(e).__name__, str(e)[:100])
        return None


# ---------- each stored part ----------
def page_facts(region: str, sym: str) -> dict | None:
    from ..intel import routes
    return routes.public_facts(region, sym) if callable(routes.public_facts) else None


def long_page(region: str, sym: str) -> dict | None:
    """The whole Screener page the server holds in memory from its last read (never a read): IN only."""
    if region != "IN":
        return None
    from .. import main
    key = re.sub(r"[^A-Z0-9&\-]", "", sym.upper())
    got = main.research_hub.screener.kept.get(key)
    return json.loads(json.dumps(got, default=str)) if isinstance(got, dict) else None


def long_piece(region: str, sym: str) -> dict | None:
    """Plan 3.4's stored long piece (kind "company:long"), once phase 1 keeps it."""
    from .. import computed, figure_scale
    hit = computed.get("company:long", [region, sym], count=False)
    v = hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None
    # ov252: a piece kept before the rule for figures filed at the wrong scale has them still
    return figure_scale.tables_checked(v, v["tables"], figure_scale.cap_of_facts(_quiet(page_facts, region, sym))) if v and v.get("tables") else v


def named_holders(region: str, sym: str) -> dict | None:
    if region != "IN":
        return None
    from .. import db, shareholders
    got = db.json_value(db.get_setting(shareholders.KEY + sym), {})
    return got if isinstance(got, dict) and got.get("q") else None


def deal_items(region: str, sym: str, today: date) -> dict | None:
    """The stored deal days (the whole market's, deals.DAY_KEY) that name the company, newest first, and its latest open-market buy."""
    if region != "IN":
        return None
    from .. import db, deals
    out = []
    for key, raw in db.all_settings_with_prefix(deals.DAY_KEY):
        day = key[len(deals.DAY_KEY):]
        if day < (today - timedelta(days=DEAL_DAYS)).isoformat():
            continue
        rows = db.json_value(raw, [])
        out += [r for r in rows if isinstance(r, dict) and r.get("symbol") == sym]
    buys = (db.json_value(db.get_setting(deals.BUYS_KEY), {}) or {}).get("buys") or {}
    out.sort(key=lambda r: (str(r.get("filed") or r.get("date") or ""), str(r.get("id") or "")), reverse=True)
    return {"items": out, "latest_buy": buys.get(sym), "kept_days": deals.KEEP_DAYS}


def report_card(region: str, sym: str) -> dict | None:
    from .. import report_card as RC
    got = RC.stored(f"US:{sym}" if region == "US" else sym)
    return {k: v for k, v in got.items() if k != "score"} if isinstance(got, dict) else None


def business_read(region: str, sym: str) -> dict | None:
    from .. import deepdive
    return deepdive.stored(f"US:{sym}" if region == "US" else sym)


def kpi_figures(region: str, sym: str) -> dict | None:
    if region == "US":                          # R211: the measures its latest earnings release states (intel/us_release), in the same shape
        from ..intel import us_release
        return us_release.stored(sym)
    if region != "IN":
        return None
    from ..intel import kpi_collect
    return kpi_collect.stored(sym)


def red_flags(region: str, sym: str, today: date) -> list[dict]:
    from .. import redflags
    rows = redflags.current(region, redflags.flags.between(region, today - timedelta(days=FLAG_DAYS), today))
    return sorted((i for i in rows if isinstance(i, dict) and i.get("symbol") == sym), key=lambda i: (i.get("at") or "", str(i.get("id"))),
                  reverse=True)


def documents(region: str, sym: str) -> list[dict] | None:
    from .. import doc_store
    s = doc_store.store()
    if s is None or not hasattr(s, "of_company"):
        return None
    return s.of_company(region, sym, LIST_MAX["filings.documents"])


def results_days(region: str, sym: str) -> dict:
    from .. import results
    past = results.load_past(region)
    return {"calendar": results.lookup(region, sym), "past": (past.get("rows") or {}).get(sym),
            **({"when": w} if (w := (past.get("when") or {}).get(sym)) else {}),
            "moves": (results.load_moves(region).get("rows") or {}).get(sym)}


def price_bars(region: str, sym: str) -> list[dict] | None:
    from ..deckkit.market import bars_from_cache
    bars = bars_from_cache(sym, region)
    return [{"t": str(b.get("t"))[:10], "c": b.get("c")} for b in bars or [] if isinstance(b, dict) and b.get("c") is not None] or None


def peers(region: str, sym: str) -> dict | None:
    """The peers' identities from the stored index (company_tables.peers_view; us211: a US company's by business and size,
    figures/us_peers), never their pages."""
    from .. import company_tables
    if region == "US":
        from .figures import us_peers
        if (got := us_peers.stored(sym)) is not None:
            return got
    v = company_tables._peers(region, sym, {"full": True, "export": False})
    if not isinstance(v, dict):
        return None
    members = [{"symbol": x.get("symbol"), "name": x.get("name")}
               for x in v.get("rows") or [] if isinstance(x, dict) and x.get("symbol") and x.get("symbol") != sym]
    return {"members": members, "basis": v.get("basis"), "basis_words": v.get("basis_words"), "lender": v.get("lender"), "as_of": v.get("as_of")}


def kept_pieces(region: str, sym: str) -> dict | None:
    """cdeck2a: the kept trades, filings and month-end closes (figures/kept.py), each None when not kept."""
    from .figures import kept
    from ..deckkit.market import INDEX
    got = {"trades": kept.stored(kept.TRADES_KIND, region, sym), "filings": kept.stored(kept.FILINGS_KIND, region, sym),
           "closes": kept.stored(kept.CLOSES_KIND, region, sym)}
    if not any(got.values()):
        return None
    code, name = INDEX.get(region, ("", ""))
    idx = kept.stored(kept.CLOSES_KIND, region, code) if code else None
    got["index"] = {"code": code, "name": name, "closes": idx} if idx else None
    return got


def filed_piece(region: str, sym: str) -> dict | None:
    """cdeck3a: the kept results filings (figures/results_xbrl.py), None when not read yet; depth210: a US company's filed lines
    (figures/us_lines.py) under the same kind."""
    from .figures import results_xbrl
    return results_xbrl.stored(region, sym)


def us_owners(sym: str) -> dict | None:
    """us211: the kept schedules of holders above 5%, insiders' forms and proxy table (figures/us_owners), None when not read yet."""
    from .figures import us_owners as UO
    return UO.stored(sym)


def rating_reads(region: str, sym: str) -> dict | None:
    """cdeck3a follow-up: the quote-checked reads of rating letters whose summary named no action (figures/ratings.py), None when none."""
    if region != "IN":
        return None
    from .figures import ratings
    return ratings.stored_reads(region, sym)


def listed_stakes(region: str, sym: str, name: str | None, today: date) -> dict | None:
    """rel215: the listed companies whose stored shareholding patterns name this one, with its stake in each (figures/stakes.py)."""
    from .figures import stakes
    return stakes.stored(region, sym, name, today)


def themes(region: str, sym: str) -> list[dict]:
    from .. import public_themes
    return [{"url": h, "theme": t, "layer": layer} for h, t, layer in (public_themes.themes_of(region).get(sym) or [])]


def entry(region: str, sym: str) -> dict | None:
    """Its kept encyclopedia entry (company_entries), for the line on what it does where no words of its own give one."""
    from .. import company_entries
    return company_entries.kept(region, sym)


# ---------- the whole capture ----------
def collect(region: str, sym: str, today: date | None = None, wants: bool = True) -> dict:
    """Every stored input of one company (see the module's note); nothing read from a source. `wants` False (the nightly check): nothing asked for
    behind it either."""
    today = today or date.today()
    facts = _quiet(page_facts, region, sym)
    long = _quiet(long_page, region, sym)
    read = _quiet(business_read, region, sym)
    biz = (read or {}).get("business") if isinstance(read, dict) else None
    data = {
        "schema": SCHEMA, "source": "admin", "region": region, "symbol": sym, "as_of": today.isoformat(),
        "page_facts": facts,
        "quarters": (facts or {}).get("quarters") if isinstance(facts, dict) else None,
        "long": {"page": long, "basis": (long or {}).get("basis"), "fetched_at": (long or {}).get("fetched_at")} if long else None,
        "long_piece": _quiet(long_piece, region, sym),
        "shareholding": {"categories": (long or {}).get("shareholding"), "named": _quiet(named_holders, region, sym)},
        "deals": _quiet(deal_items, region, sym, today),
        "report_card": _quiet(report_card, region, sym),
        "business": {"read": read} if read else None,
        "segments": (biz or {}).get("segments") if isinstance(biz, dict) else None,
        "kpi_collect": _quiet(kpi_figures, region, sym),
        "sector_metrics": _quiet(_sector_metrics, region, sym, wants),
        "filings": {"page": (facts or {}).get("filings") if isinstance(facts, dict) else None,
                    "red_flags": _quiet(red_flags, region, sym, today), "documents": _quiet(documents, region, sym),
                    "results": _quiet(results_days, region, sym)},
        "prices": {"bars": _quiet(price_bars, region, sym)},
        "peers": _quiet(peers, region, sym),
        "themes": _quiet(themes, region, sym),
        "kept": _quiet(kept_pieces, region, sym),
        "filed": _quiet(filed_piece, region, sym),
        "rating_reads": _quiet(rating_reads, region, sym),
        "entry": _quiet(entry, region, sym),
    }
    if region == "IN":
        data["stakes"] = _quiet(listed_stakes, region, sym, (facts or {}).get("name"), today)
    if region == "US":                          # us211: its owners and its insiders' transactions (figures/us_owners)
        data["us_owners"] = _quiet(us_owners, sym)
    if not (facts or {}).get("name"):
        # R209 (the comparison page while Reliance's page was being rebuilt: titled "Reliance", its symbol): the statements page's own name,
        # else the market list's
        data["listed_name"] = (long or {}).get("name") or _quiet(listed_name, region, sym)
    return bounded(data)


def listed_name(region: str, sym: str) -> str | None:
    """The company's name in the market's kept list of companies, a name in capitals in ordinary case."""
    from .. import stock_pages
    hit = stock_pages.find(region, sym)
    return stock_pages.proper_name(hit[1].get("name"), sym) if hit else None


def _sector_metrics(region: str, sym: str, wants: bool = True):
    from ..intel import sector_metrics
    got = sector_metrics.stored(region, sym)
    if wants:
        sector_metrics.want_history(region, sym, got)     # hist201: a lender's or insurer's earlier quarters read once, on the worker
    return got


def size(data: dict) -> int:
    return len(json.dumps(data, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8"))


def bounded(data: dict, limit: int = MAX_BYTES) -> dict:
    """The capture cut to its bound: each long list to its newest LIST_MAX items, then the TRIM parts dropped in order until its JSON is at
    most `limit` bytes. What was cut is named in `trimmed` (["deals.items 1200 -> 300", "prices.bars"])."""
    trimmed = []
    for path, n in LIST_MAX.items():
        a, b = path.split(".")
        v = (data.get(a) or {}).get(b) if isinstance(data.get(a), dict) else None
        if isinstance(v, list) and len(v) > n:
            data[a][b] = v[:n]
            trimmed.append(f"{path} {len(v)} -> {n}")
    for a, b in TRIM:
        if size(data) <= limit:
            break
        if isinstance(data.get(a), dict) and data[a].get(b) is not None:
            data[a][b] = None
            trimmed.append(f"{a}.{b}")
    if trimmed:
        data["trimmed"] = trimmed
    return data


@router.get("/admin/company-engine/inputs/{region}/{symbol}")
def company_inputs(region: str, symbol: str, profile=Depends(admin_profile)):
    # the owner check is admin.admin_profile, as on every /admin route (test_every_admin_route_requires_the_admin_profile); GET only
    r, sym = str(region or "").upper(), str(symbol or "").strip().upper()
    if r not in REGIONS:
        err(400, "bad_region", "The market is IN or US.")
    if not SYMBOL.match(sym):
        err(400, "bad_symbol", "That isn't a company symbol.")
    return ok(collect(r, sym))
