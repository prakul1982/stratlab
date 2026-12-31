"""seo208 (ideas207 A1): public IPO pages for India, drawn on the server for visitors and search engines.

- /ipo/in: the issues open now, upcoming, closed and awaiting listing, listed in the last few months, and the offer documents filed lately.
- /ipo/in/listed: every issue listed in the last 24 months (the IPO history kept for the IPO study), with how it listed.
- /ipo/in/<issue>: one issue: its dates, price band, lot and minimum, size (fresh issue and offer for sale), the bids by category, how it
  listed, the company's figures read from its offer document, the documents themselves, and the questions people ask about it.

Everything comes from what the IPO job already stores (ipo:rows:IN, ipo:history:IN and the offer documents' facts): drawing a page reads
nothing from any exchange. The signed-in extras stay in the app: the summary of the offer document (Basic) and IPO alerts (Basic), with a
plain "Sign in" link. The IPO lists, each issue's facts, its bids and its trading since listing are for everyone in the app too (plans.py),
so the public page shows no more than a Free account sees. No grey market premium: it is not an official figure (said on the page)."""
import json
import re
from datetime import datetime, timezone
from html import escape as e

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db
from . import ipo as I
from . import seo_kit as K
from . import stock_pages as sp
from .config import settings

router = APIRouter(tags=["public pages"])
LIST_TTL = 300                 # the lists: the bids of an open issue are read every quarter hour, so a page is at most five minutes behind
OPEN_TTL = 300                 # an issue open, upcoming or awaiting listing
DONE_TTL = 3600                # an issue listed, withdrawn or only filed: its facts change once a day at most
FILED_SHOWN = 30               # offer documents filed, on the index page
PAGE_STAGES = ("upcoming", "open", "closed", "listed")     # the stages whose pages are offered to search engines
SEGMENT = {"mainboard": "Main board", "sme": "SME"}
# Release 225: the smallest bid on the SME board (ipo.min_lots)
SME_RULE = "SEBI's rule for the SME board is at least two lots and more than ₹2 lakh."
STAGE_WORD = {"upcoming": "Upcoming", "open": "Open for bidding", "closed": "Closed, awaiting listing", "listed": "Listed",
              "filed": "Offer document filed", "withdrawn": "Withdrawn"}
SOURCE = ("NSE and BSE public-issue pages and SEBI's filings, as StratLab's IPO tracker reads them (dates, price band, lot, size and bids), "
          "the offer documents themselves (the company's figures), and the exchanges' closing prices (trading since listing)")

_hist: dict = {"raw": None, "rows": []}


def history_rows() -> list[dict]:
    """The IPO history's rows (ipo_history: every Indian issue listed in the last 24 months), parsed once per change of the stored text."""
    from . import ipo_history
    try:
        raw = db.get_setting(ipo_history.HIST_KEY)
    except Exception:
        return []
    if raw is None or raw != _hist["raw"]:
        got = db.json_value(raw, {})
        _hist.update(raw=raw, rows=[r for r in (got.get("rows") or []) if isinstance(r, dict) and r.get("id")])
    return [dict(r) for r in _hist["rows"]]


def rows_and_slugs() -> tuple[dict, list[dict], dict[str, str]]:
    """(the live list as ipo.load gives it, every Indian row with a page — live first, then the history's issues the live list no longer
    holds — and {slug: row id}). An issue's slug is its name's ("bonfiglioli-transmissions"); a second issue with the same name takes
    its id's tail. Social Stock Exchange raises are not IPOs: no page."""
    live = I.load("IN")
    seen, rows = set(), []
    for r in live["rows"] + history_rows():
        if r.get("id") in seen or r.get("social") or r.get("market", "IN") != "IN":
            continue
        seen.add(r["id"])
        rows.append({"market": "IN", **r})
    slugs: dict[str, str] = {}
    for r in sorted(rows, key=lambda r: (str(r.get("listing") or r.get("open") or r.get("filed") or ""), r["id"])):
        s = K.slug(r.get("name"))
        if s in slugs:
            s = f"{s}-{r['id'].rsplit('-', 1)[-1]}"
        r["_slug"] = s
        slugs[s] = r["id"]
    return live, rows, slugs


SLUGS_KEY = "ipo:slugs:IN"
SLUGS_MAX = 4000                    # addresses kept, the newest last: years of issues
# what an address may carry after the issue's own name: an id's tail, or the words of the document it was first read from
_TAIL = re.compile(r"(?:-(?:\d+|draft|updated|red|herring|prospectus|drhp|udrhp|rhp|offer|document|addendum|corrigendum|abridged|ipo|sme|issue|public|price|band|"
                   r"l|li|lim|limi|limit|limite|limited|lt|ltd|p|pv|pvt|pr|pri|priv|priva|privat|private))+$")


def keep_slugs() -> None:
    """Each address the issues have now, kept with the issue it opens, so an issue renamed later (the offer document's name, then the exchange's)
    still answers at its old one (moved_to). Called when the list is saved."""
    _live, rows, _slugs = rows_and_slugs()
    now = {r["_slug"]: r["id"] for r in rows}
    old = db.json_value(db.get_setting(SLUGS_KEY), {})
    old = old if isinstance(old, dict) else {}
    if any(old.get(s) != i for s, i in now.items()):
        db.set_setting(SLUGS_KEY, json.dumps(dict([*((s, i) for s, i in old.items() if s not in now), *now.items()][-SLUGS_MAX:]), separators=(",", ":")))


def moved_to(slug: str, rows: list[dict], slugs: dict[str, str]) -> str | None:
    """The address an old one leads to now, or None: the same issue under its new name (keep_slugs), else the issue whose name the old address
    starts with, when all that follows it is an id's tail, the word Limited cut short, or its document's words ("-red-herring-prospectus")."""
    try:
        rid = (db.json_value(db.get_setting(SLUGS_KEY), {}) or {}).get(slug)
    except Exception:
        rid = None
    row = next((r for r in rows if r["id"] == rid), None) if rid else None
    if row:
        return path(row)
    short = _TAIL.sub("", slug)
    return f"/ipo/in/{short}" if short != slug and short in slugs else None


def path(row: dict) -> str:
    return f"/ipo/in/{row['_slug']}"


def public_path(rid: str) -> str | None:
    """The public page of the issue with the app's id `rid`, for the app's issue page to share; None for one with no page (a US offering, a
    Social Stock Exchange raise)."""
    _live, rows, _slugs = rows_and_slugs()
    row = next((r for r in rows if r["id"] == rid), None)
    return path(row) if row else None


def _perf(row: dict, now: datetime) -> dict | None:
    """How the issue has traded since listing, from the stored figures and the stored official closes (ipo.official_perf: nothing read)."""
    try:
        return I.official_perf(row, row.get("perf"), now)
    except Exception:
        return row.get("perf") if isinstance(row.get("perf"), dict) else None


def band(p: dict) -> str:
    if p.get("price"):
        return K.inr(p["price"], 0 if float(p["price"]).is_integer() else 2)
    lo, hi = p.get("low"), p.get("high")
    if lo and hi and lo != hi:
        return f"{K.inr(lo, 0 if float(lo).is_integer() else 2)} to {K.inr(hi, 0 if float(hi).is_integer() else 2)}"
    return K.inr(hi or lo, 0) if (hi or lo) else "–"


def size_text(p: dict, with_usd: bool = True) -> str:
    if not p.get("size"):
        return "–"
    basis = {"stated": "", "at the top of the price band": "at the top of the price band", "at the issue price": "at the issue price",
             "shares at the top of the price band": "the shares at the top of the price band", "shares at the issue price": "the shares at the issue price"}
    b = basis.get(p.get("size_basis") or "", "")
    return K.crore(p["size"]) + (K.usd_of_crore(p["size"]) if with_usd else "") + ((f", {b}" if b.startswith("at ") else f", for {b}") if b else "")


def parts_text(p: dict) -> str:
    parts = p.get("size_parts") or {}
    bits = []
    if parts.get("fresh_cr"):
        bits.append(f"fresh issue {K.crore(parts['fresh_cr'])}")
    elif parts.get("fresh"):
        bits.append(f"fresh issue of {K.count(parts['fresh'])} shares")
    if parts.get("ofs_cr"):
        bits.append(f"offer for sale {K.crore(parts['ofs_cr'])}")
    elif parts.get("ofs"):
        bits.append(f"offer for sale of {K.count(parts['ofs'])} shares")
    if not bits:
        if p.get("fresh"):
            bits.append(f"fresh issue of {K.count(p['fresh'])} shares")
        if p.get("ofs"):
            bits.append(f"offer for sale of {K.count(p['ofs'])} shares")
    return "; ".join(bits)


def when(iso, expected: bool = False) -> str:
    d = K.day(iso)
    return f"{d} (expected)" if d and expected else d or "–"


def stamp(text) -> str:
    """The exchange's "2026-10-19 19:00" as "19 Oct 2026, 7:00 pm"; anything else as it is."""
    t = str(text or "")
    d, _, hm = t.partition(" ")
    return f"{K.day(d)}, {clock(hm)}" if K.day(d) and clock(hm) else (K.day(d) or t)


def clock(hm: str | None) -> str:
    try:
        h, m = (int(x) for x in str(hm).split(":"))
    except (TypeError, ValueError):
        return ""
    return f"{(h % 12) or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def status_line(p: dict, perf: dict | None) -> str:
    """One sentence on where the issue stands, from its dates."""
    s = p["stage"]
    if s == "open":
        t = clock(p.get("close_time"))
        return f"Bidding closes on {K.day(p['close'])}" + (f" at {t}" if t else "") + "."
    if s == "upcoming":
        return f"Bidding opens on {K.day(p['open'])} and closes on {K.day(p['close'])}." if p.get("open") else "Dates not yet announced."
    if s == "closed":
        lst = p.get("listing")
        return f"Bidding closed on {K.day(p['close'])}." + (f" Listing {'expected ' if p.get('listing_expected') else ''}on {K.day(lst)}." if lst else "")
    if s == "listed":
        out = f"Listed on {K.day(p.get('listing'))}." if p.get("listing") else "Listed."
        if perf and perf.get("listing_price") and perf.get("issue_price"):
            out += (f" It opened at {K.inr(perf['listing_price'])} against an issue price of {K.inr(perf['issue_price'])}"
                    f" ({K.pct(perf.get('listing_change_pct'), sign=True)}).")
        return out
    if s == "filed":
        return f"Offer document filed with SEBI on {K.day(p.get('filed'))}; no bidding dates yet." if p.get("filed") else "Offer document filed; no bidding dates yet."
    if s == "withdrawn":
        return f"The exchange lists this issue as {e(str(p.get('issue_status') or 'withdrawn'))}."
    return ""


# ---------- one issue ----------
def faq_items(p: dict, perf: dict | None, name: str) -> list[tuple[str, str]]:
    out = []
    n = f"the {name} IPO"
    if p.get("open") and p.get("close") and p["stage"] in ("upcoming", "open", "closed", "listed"):
        t = clock(p.get("close_time"))
        out.append((f"When does {n} open and close?", f"Bidding {'opened' if p['stage'] != 'upcoming' else 'opens'} on {K.day(p['open'])} and "
                    f"{'closed' if p['stage'] in ('closed', 'listed') else 'closes'} on {K.day(p['close'])}" + (f" at {t}" if t else "") + "."))
    if p.get("high") or p.get("price"):
        what = (f"The issue price is {K.inr(p['price'], 2)} a share." if p.get("price") else
                f"The price band is {band(p)} a share.")
        out.append((f"What is the price band of {n}?", what))
    if p.get("lot"):
        a = f"One lot is {K.count(p['lot'])} shares."
        if p.get("lot_amount"):
            a += f" At the {'issue price' if p.get('price') else 'top of the price band'}, one lot costs {K.inr(p['lot_amount'], 0)}{K.usd_of_rupees(p['lot_amount'])}."
            if p["min_lots"] > 1:
                a += f" The smallest bid is {p['min_lots']} lots, {K.inr(p['min_amount'], 0)}: {SME_RULE}"
        out.append((f"What is the lot size of {n}?", a))
    if p.get("size"):
        parts = parts_text(p)
        out.append((f"How big is {n}?", f"The issue is {size_text(p)}" + (f": {parts}" if parts else "") + "."))
    if p.get("allotment") and p["stage"] in ("open", "closed", "upcoming"):
        out.append((f"When is the allotment of {n}?",
                    f"Allotment is {'expected ' if p.get('allotment_expected') else ''}on {K.day(p['allotment'])}"
                    + (", the day SEBI's timetable gives (the working day after bidding closes)." if p.get("allotment_expected") else ".")))
    if p.get("listing") and p["stage"] in ("open", "closed", "upcoming"):
        out.append((f"When is the listing date of {n}?",
                    f"Listing is {'expected ' if p.get('listing_expected') else ''}on {K.day(p['listing'])}"
                    + (", the day SEBI's timetable gives (three working days after bidding closes), until the exchange publishes it." if p.get("listing_expected") else ".")))
    sub = p.get("_sub")
    if sub and sub.get("times") is not None:
        rows = [r for r in sub.get("rows") or [] if r.get("sr") != "total" and r.get("times") is not None]
        by = "; ".join(f"{r['label']} {K.times(r['times'])}" for r in rows[:5])
        live = p["stage"] == "open"
        out.append((f"How many times was {n} subscribed?",
                    f"{'So far, bids' if live else 'Bids'} came to {K.times(sub['times'])} the shares on offer"
                    + (f" ({by})" if by else "") + (f", as of {stamp(sub['as_of'])}" if sub.get("as_of") else "") + "."))
    if perf and perf.get("listing_price") and p["stage"] == "listed":
        a = (f"It opened at {K.inr(perf['listing_price'])} on its first day of trading, {K.pct(perf.get('listing_change_pct'), sign=True)} "
             f"against the issue price of {K.inr(perf.get('issue_price'))}.")
        if perf.get("latest") and perf.get("latest_date"):
            a += f" Its close on {K.day(perf['latest_date'])} was {K.inr(perf['latest'])}, {K.pct(perf.get('change_pct'), sign=True)} against the issue price."
        out.append((f"What was the listing price of {n}?", a))
    out.append((f"What is the grey market premium (GMP) of {n}?", K.GMP_NOTE))
    return out


def facts_html(row: dict) -> tuple[str, list[str]]:
    """The company's figures read from its offer document, as the app's issue page shows them (stored, never read here): the last three
    years' revenue and profit, the promoters and what the money is for. ("", []) while nothing has been read."""
    try:
        f = I.facts_view(row)
    except Exception:
        return "", []
    if f.get("state") != "ready":
        return "", []
    parts, said = [], []
    fin = f.get("financials") or {}
    if fin.get("years") and fin.get("rows"):
        unit = str(fin.get("unit") or "")
        head = [("Year", "l")] + [(str(y), "") for y in fin["years"]]
        rows = [[e(str(r.get("label") or ""))] + [K.number(v) for v in (r.get("values") or [])][:len(fin["years"])]
                for r in fin["rows"] if r.get("values")]
        if rows:
            parts.append(f"<h2>The company's figures</h2><p class=\"small muted\">From the {e(I.DOC_NAMES.get(f.get('kind') or '', 'offer document'))}"
                         + (f", page {e(str(fin['page']))}" if fin.get("page") else "") + (f", in {e(unit)}" if unit else "")
                         + ", as the company reported them.</p>" + K.table("Revenue and profit from the offer document", head, rows, sort=False, stack=False))
            said.append("figures")
    if f.get("promoters"):
        parts.append("<h2>Promoters</h2><p>" + e(", ".join(str(x) for x in f["promoters"][:12])) + ".</p>")
        said.append("promoters")
    obj = f.get("objects") or {}
    text = K.clean(obj.get("text"))
    if text:
        lines = ""
        tbl = obj.get("table") or {}
        if tbl.get("rows"):
            lines = "<ul>" + "".join(f"<li>{e(K.clean(x.get('label')))}" + (f": {e(str(x['figures']))}" if x.get("figures") else "") + "</li>"
                                     for x in tbl["rows"] if K.clean(x.get("label"))) + "</ul>"
        parts.append("<h2>What the money is for</h2><blockquote class=\"note\">" + e(text) + "</blockquote>" + lines
                     + (f"<p class=\"small muted\">The offer document's own words, page {e(str(obj['page']))}.</p>" if obj.get("page") else ""))
        said.append("objects")
    return "".join(parts), said


def issue_page(row: dict, now: datetime) -> str:
    site = settings.PUBLIC_SITE_URL
    p = I.public(row, now, I.split_of(row))
    perf = _perf(row, now) if p["stage"] == "listed" else None
    sub = row.get("sub") if isinstance(row.get("sub"), dict) else None
    p["_sub"] = sub
    short = short_name(row)
    canonical = site + path(row)
    crumbs, trail = K.crumbs([("IPOs", "/ipo/in"), (short, path(row))])
    stage = p["stage"]
    body = [crumbs, f'<h1>{e(short)} IPO</h1><p class="lede"><span class="stage" data-s="{e(stage)}">{e(STAGE_WORD.get(stage, stage))}</span> '
            f"{status_line(p, perf)}</p>"]
    seg = SEGMENT.get(row.get("segment") or "")
    key = [("Bidding", f"{K.day(p['open'])} to {K.day(p['close'])}" + (f", until {clock(p.get('close_time'))} on the last day" if clock(p.get("close_time")) else "") if p.get("open") and p.get("close") else ""),
           ("Price band" if not p.get("price") else "Issue price", band(p) + " a share" if (p.get("high") or p.get("price")) else ""),
           ("Lot size", f"{K.count(p['lot'])} shares" if p.get("lot") else ""),
           ("One lot costs", (K.inr(p["lot_amount"], 0) + K.usd_of_rupees(p["lot_amount"]) + (" at the top of the band" if not p.get("price") else "")) if p.get("lot_amount") else ""),
           ("Smallest bid", f"{p['min_lots']} lots, {K.inr(p['min_amount'], 0)}{K.usd_of_rupees(p['min_amount'])}" if (p.get("min_lots") or 1) > 1 else ""),
           ("Issue size", size_text(p)),
           ("Made up of", parts_text(p)),
           ("Allotment", when(p.get("allotment"), p.get("allotment_expected")) if p.get("allotment") else ""),
           ("Shares credited", when(p.get("credit"), True) if p.get("credit") else ""),
           ("Listing", when(p.get("listing"), p.get("listing_expected")) if p.get("listing") else ""),
           ("Exchanges", " and ".join(row.get("exchanges") or []) + (f" ({seg})" if seg else "")),
           ("Face value", K.inr(p["face_value"], 0 if float(p["face_value"]).is_integer() else 2) + " a share" if p.get("face_value") else ""),
           ("Issue type", e(str(p.get("issue_type") or ""))),
           ("Industry", e(str(p.get("industry") or ""))),
           ("Filed with SEBI", K.day(p.get("filed")) if stage == "filed" else "")]
    body.append(K.facts_list(key))
    if p.get("size_was"):
        body.append(f'<p class="small muted">The issue\'s size read {K.crore(p["size_was"].get("amount"))} until {K.day(p["size_was"].get("on"))}, when the exchange\'s figure changed.</p>')
    if p.get("anchor_shares"):
        body.append(f'<p class="small muted">The issue includes {K.count(p["anchor_shares"])} shares for anchor investors, which the exchange\'s bid table leaves out.</p>')
    # the bids by category, as the exchange's page gives them
    if sub and sub.get("rows"):
        rows = [[e(str(r.get("label") or "")), (K.count(r.get("offered")), r.get("offered") or 0), (K.count(r.get("bid")), r.get("bid") or 0),
                 (K.times(r.get("times")), r.get("times") or 0)] for r in sub["rows"]]
        live = stage == "open"
        body.append(f"<h2>Subscription{' so far' if live else ''}</h2>"
                    + f'<p class="small muted">Shares bid for against shares offered, by category, as the exchange counts them'
                    + (f", as of {e(stamp(sub.get('as_of')))}" if sub.get("as_of") else "") + (". Read again every 15 minutes while bidding is open." if live else ".") + "</p>"
                    + K.table("Subscription by category", [("Category", "l"), ("Shares offered", ""), ("Shares bid for", ""), ("Subscribed", "")], rows))
    if perf and (perf.get("listing_price") or perf.get("latest")):
        rows = []
        if perf.get("issue_price"):
            rows.append(["Issue price", K.inr(perf["issue_price"]), "–"])
        if perf.get("listing_price"):
            rows.append([f"Opening price on {K.day(perf.get('listed') or p.get('listing'))}", K.inr(perf["listing_price"]), K.change(perf.get("listing_change_pct"))])
        if perf.get("day_close"):
            rows.append(["Close on the listing day", K.inr(perf["day_close"]), K.change(perf.get("day_change_pct"))])
        if perf.get("latest"):
            rows.append([f"Latest close ({K.day(perf.get('latest_date'))})" if perf.get("latest_date") else "Latest close", K.inr(perf["latest"]), K.change(perf.get("change_pct"))])
        body.append("<h2>How it has traded since listing</h2>" + K.table("Prices since listing", [("", "l"), ("Price", ""), ("Against the issue price", "")], rows, sort=False, stack=False))
    facts, _said = facts_html(row)
    body.append(facts)
    docs = I.doc_links(row) if row.get("docs") else []
    if docs:
        body.append("<h2>Offer documents</h2><ul class=\"plain\">" + "".join(
            f'<li><a href="{e(d["url"])}" rel="noopener nofollow">{e(d["label"])}</a> <span class="muted small">'
            + e(" · ".join(x for x in (d.get("source"), K.day(d.get("date"))) if x)) + "</span></li>" for d in docs) + "</ul>")
    body.append(f'<p class="note">{e(K.GMP_NOTE)}</p>')
    app = f"{site}/invest/ipos/{row['id']}"
    body.append(f'<div class="card signin" data-signin><p><b>A summary of the offer document</b>, each line checked against a quote from it, and an '
                f'alert when this issue opens, closes, is allotted or lists, are on StratLab\'s Basic plan.</p>'
                f'<a class="btn" href="{e(app)}">Sign in for the summary and alerts</a></div>')
    items = faq_items(p, perf, short)
    qa, ld = K.faq(items, f"Questions about the {short} IPO")
    body.append(qa)
    if row.get("symbol") and stage == "listed":
        hit = sp.find("IN", row["symbol"])
        if hit:
            body.append(f'<p>The company\'s own page: <a href="{e(sp.path("IN", hit[0]))}">{e(short)} share price, financials and filings</a>.</p>')
    body.append(K.links([("/ipo/in", "All IPOs in India"), ("/ipo/in/listed", "IPOs listed in the last 24 months"), ("/market/in", "Market data today")], "More IPOs"))
    body.append(K.source(SOURCE, K.day(row.get("detail_at") or row.get("sub_read") or now.isoformat())))
    if K.fx_line() and (p.get("size") or p.get("min_amount")):
        body.append(f'<p class="small muted" data-fx>{e(K.fx_line())}</p>')
    title = (f"{short} IPO: listing price, subscription and dates" if stage == "listed" else
             f"{short} IPO: dates, price band, lot size and subscription" if stage in ("open", "upcoming", "closed") else f"{short} IPO")
    bits = [status_line(p, perf)]
    if p.get("high") or p.get("price"):
        bits.append(f"{'Issue price' if p.get('price') else 'Price band'} {band(p)}")
    if p.get("lot"):
        bits.append(f"lot {K.count(p['lot'])} shares")
    if p.get("size"):
        bits.append(f"size {K.crore(p['size'])}")
    if sub and sub.get("times") is not None:
        bits.append(f"subscribed {K.times(sub['times'])}")
    desc = f"{short} IPO: " + "; ".join(b.rstrip(".") for b in bits if b) + "."
    robots = "index,follow" if stage in PAGE_STAGES else "noindex,follow"
    return K.page(title, desc, canonical, "".join(body), ld=[trail, *ld], robots=robots, src="ipo", sign_in=app)


# ---------- the lists ----------
def short_name(row: dict) -> str:
    """The issuer's name as the pages say it: "Bonfiglioli Transmissions" (the "Limited" left off)."""
    return K.SLUG_DROP.sub("", sp.tidy_in_name(row.get("name") or "") or "").strip(" ,.") or row["id"]


def _name_cell(row: dict) -> tuple[str, str]:
    name = short_name(row)
    seg = SEGMENT.get(row.get("segment") or "")
    return (f'<a href="{e(path(row))}">{e(name)}</a>' + (f' <span class="muted">{e(seg)}</span>' if seg == "SME" else ""), name.lower())


def _iso_v(iso) -> str:
    return str(iso or "")[:10]


def index_page(now: datetime) -> str:
    site = settings.PUBLIC_SITE_URL
    live, rows, _slugs = rows_and_slugs()
    ids = {r["id"] for r in live["rows"]}
    by: dict[str, list] = {}
    for r in rows:
        if r["id"] not in ids:
            continue
        p = I.public(r, now)
        by.setdefault(p["stage"], []).append((r, p))
    crumbs, trail = K.crumbs([("IPOs", "/ipo/in")])
    today = now.astimezone(I.IST).date().isoformat()
    body = [crumbs, "<h1>IPOs in India</h1>",
            f'<p class="lede">Every public issue on NSE and BSE, main board and SME: the ones open for bidding now, the ones coming up, the ones '
            f"waiting to list and the ones listed in the last four months, with their dates, price band, lot, size and the bids so far. "
            f"As of {e(K.day_long(today))}.</p>"]
    nav = [(f"#{k}", t) for k, t in (("open", "Open now"), ("upcoming", "Upcoming"), ("closed", "Awaiting listing"), ("listed", "Listed recently"),
                                       ("filed", "Documents filed")) if by.get(k)]
    body.append(K.links(nav, "Lists on this page"))

    def sub_cell(p):
        t = (p.get("sub") or {}).get("times") if isinstance(p.get("sub"), dict) else None
        return (K.times(t), t) if t is not None else ("–", -1)

    def lot_cell(p):
        return (K.count(p["lot"]), p["lot"]) if p.get("lot") else ("–", 0)

    def min_cell(p):
        return (K.inr(p["min_amount"], 0), p["min_amount"]) if p.get("min_amount") else ("–", 0)

    def size_cell(p):
        return (K.crore(p["size"]), p["size"]) if p.get("size") else ("–", 0)

    def band_cell(p):
        return (band(p), p.get("price") or p.get("high") or 0)

    sections = []
    if by.get("open"):
        rs = sorted(by["open"], key=lambda x: (x[1].get("close") or "", x[0]["name"]))
        sections.append(("open", "Open for bidding now", "Bidding closes at the exchange's time on the last day.",
                         [("Company", "l"), ("Closes", ""), ("Price band", ""), ("Lot", ""), ("Smallest bid", ""), ("Size", ""), ("Subscribed so far", "")],
                         [[_name_cell(r), (K.day(p["close"]), _iso_v(p["close"])), band_cell(p), lot_cell(p), min_cell(p), size_cell(p), sub_cell(p)] for r, p in rs]))
    if by.get("upcoming"):
        rs = sorted(by["upcoming"], key=lambda x: (x[1].get("open") or "", x[0]["name"]))
        sections.append(("upcoming", "Upcoming", "Issues with bidding dates set.",
                         [("Company", "l"), ("Opens", ""), ("Closes", ""), ("Price band", ""), ("Lot", ""), ("Smallest bid", ""), ("Size", "")],
                         [[_name_cell(r), (K.day(p["open"]), _iso_v(p["open"])), (K.day(p["close"]), _iso_v(p["close"])), band_cell(p), lot_cell(p), min_cell(p), size_cell(p)]
                          for r, p in rs]))
    if by.get("closed"):
        rs = sorted(by["closed"], key=lambda x: (x[1].get("listing") or x[1].get("close") or "", x[0]["name"]))
        sections.append(("closed", "Closed, awaiting listing", "Listing dates marked expected are SEBI's timetable until the exchange publishes its own.",
                         [("Company", "l"), ("Closed", ""), ("Listing", ""), ("Price band", ""), ("Subscribed", "")],
                         [[_name_cell(r), (K.day(p["close"]), _iso_v(p["close"])), (when(p.get("listing"), p.get("listing_expected")), _iso_v(p.get("listing"))),
                           band_cell(p), sub_cell(p)] for r, p in rs]))
    if by.get("listed"):
        rs = sorted(by["listed"], key=lambda x: (x[1].get("listing") or ""), reverse=True)

        def perf_cells(r):
            perf = _perf(r, now) or {}
            return [(K.inr(perf.get("issue_price")), perf.get("issue_price") or 0),
                    (K.change(perf.get("listing_change_pct")), perf.get("listing_change_pct") if perf.get("listing_change_pct") is not None else -1e9),
                    (K.change(perf.get("change_pct")), perf.get("change_pct") if perf.get("change_pct") is not None else -1e9)]
        sections.append(("listed", "Listed recently", "The opening price on the first day and the latest close, each against the issue price.",
                         [("Company", "l"), ("Listed", ""), ("Issue price", ""), ("Listing day open", ""), ("Latest close", ""), ("Subscribed", "")],
                         [[_name_cell(r), (K.day(p.get("listing")), _iso_v(p.get("listing"))), *perf_cells(r), sub_cell(p)] for r, p in rs]))
    if by.get("filed"):
        rs = sorted(by["filed"], key=lambda x: (x[1].get("filed") or ""), reverse=True)[:FILED_SHOWN]
        sections.append(("filed", "Offer documents filed", (f"The latest {len(rs)} draft or red herring prospectuses" if len(rs) > 1 else "The latest draft or red herring prospectus")
                         + " filed with SEBI that have no bidding dates yet.",
                         [("Company", "l"), ("Filed", ""), ("Document", "")],
                         [[_name_cell(r), (K.day(p.get("filed")), _iso_v(p.get("filed"))),
                           " · ".join(sorted({d["kind"] for d in I.doc_links(r) if d.get("kind")})) or "–"] for r, p in rs]))
    # Release 225: a day with nothing open says so, and names the next one (the page's first line promises "open for bidding now")
    if sections and not by.get("open"):
        nxt = sorted((x for x in by.get("upcoming") or [] if x[1].get("open")), key=lambda x: (x[1]["open"], x[0]["name"]))[:1]
        body.append('<p id="open" data-none-open><b>Open for bidding now: none.</b>' + "".join(
            f' The next to open is <a href="{e(path(r))}">{e(short_name(r))}</a> on {e(K.day(p["open"]))}.' for r, p in nxt) + "</p>")
    for k, h, note, head, trs in sections:
        body.append(f'<h2 id="{k}">{e(h)}</h2><p class="small muted">{e(note)}</p>' + K.table(h, head, trs))
    if not sections:
        body.append('<p class="muted">No issues are stored yet. The lists fill in after the IPO tracker\'s next read of the exchanges.</p>')
    body.append(f'<p><a href="/ipo/in/listed">Every IPO listed in the last 24 months</a>, with how each one listed.</p>')
    body.append(f'<p class="note">{e(K.GMP_NOTE)}</p>')
    body.append('<div class="card signin" data-signin><p><b>IPO alerts</b> when an issue opens, closes, is allotted or lists, and a summary of each offer document, '
                f'are on StratLab\'s Basic plan.</p><a class="btn" href="{e(site)}/invest/ipos">Sign in for IPO alerts</a></div>')
    items = []
    if by.get("open"):
        names = ", ".join(f"{short_name(r)} (closes {K.day(p['close'])})"
                          for r, p in sorted(by["open"], key=lambda x: x[1].get("close") or ""))
        items.append(("Which IPOs are open today?", f"As of {K.day(today)}: {names}."))
    if by.get("upcoming"):
        nxt = sorted(by["upcoming"], key=lambda x: x[1].get("open") or "")[:5]
        names = ", ".join(f"{short_name(r)} (opens {K.day(p['open'])})" for r, p in nxt)
        items.append(("Which IPOs open next?", f"As of {K.day(today)}: {names}."))
    if by.get("listed"):
        last = sorted(by["listed"], key=lambda x: x[1].get("listing") or "", reverse=True)[:5]
        names = ", ".join(f"{short_name(r)} ({K.day(p.get('listing'))})" for r, p in last)
        items.append(("Which IPOs listed most recently?", f"{names}."))
    items.append(("What is the minimum investment in an IPO?", "On the main board, one lot: the lot size times the price. On the SME board it is more: " + SME_RULE + " In the tables above, "
                  "\"Smallest bid\" is that amount at the top of the price band, which a bid at the cut-off price blocks."))
    items.append(("Why is there no grey market premium (GMP) here?", K.GMP_NOTE))
    qa, ld = K.faq(items, "Questions about IPOs in India")
    body.append(qa)
    body.append(K.links([("/market/in", "Market data today"), ("/stocks/in", "Indian companies A to Z")], "More"))
    body.append(K.source(SOURCE, K.day(live.get("as_of") or today)))
    counts = ", ".join(f"{len(by[k])} {w}" for k, w in (("open", "open"), ("upcoming", "upcoming"), ("closed", "awaiting listing")) if by.get(k))
    desc = (f"IPOs in India as of {K.day(today)}" + (f": {counts}" if counts else "") + ". Dates, price band, lot size, issue size, subscription by "
            "category and listing gains, from the exchanges and SEBI.")
    return K.page("IPOs in India: open, upcoming and recently listed", desc, site + "/ipo/in", "".join(body), ld=[trail, *ld], src="ipo",
                  sign_in=f"{site}/invest/ipos")


def listed_page(now: datetime) -> str:
    site = settings.PUBLIC_SITE_URL
    _live, rows, _slugs = rows_and_slugs()
    listed = []
    for r in rows:
        p = I.public(r, now)
        if p["stage"] == "listed" and r.get("listing"):
            listed.append((r, p))
    listed.sort(key=lambda x: x[1].get("listing") or "", reverse=True)
    crumbs, trail = K.crumbs([("IPOs", "/ipo/in"), ("Listed in the last 24 months", "/ipo/in/listed")])
    first = min((p.get("listing") for _, p in listed), default=None)
    body = [crumbs, "<h1>IPOs listed in India</h1>",
            f'<p class="lede">Every main-board and SME issue listed on NSE or BSE in the last 24 months that StratLab\'s IPO history holds: '
            f"{len(listed):,} issues{f' since {e(K.day(first))}' if first else ''}, each with its issue price, how it opened on its first day and its "
            "latest close, against the issue price.</p>"]
    trs = []
    ups = 0
    for r, p in listed:
        perf = _perf(r, now) or {}
        sub = (r.get("sub") or {}).get("times") if isinstance(r.get("sub"), dict) else None
        if (perf.get("listing_change_pct") or 0) > 0:
            ups += 1
        trs.append([_name_cell(r), (SEGMENT.get(r.get("segment") or "", "–"), r.get("segment") or ""), (K.day(p.get("listing")), _iso_v(p.get("listing"))),
                    (K.inr(perf.get("issue_price")), perf.get("issue_price") or 0),
                    (K.change(perf.get("listing_change_pct")), perf.get("listing_change_pct") if perf.get("listing_change_pct") is not None else -1e9),
                    (K.change(perf.get("change_pct")), perf.get("change_pct") if perf.get("change_pct") is not None else -1e9),
                    (K.times(sub), sub if sub is not None else -1)])
    if trs:
        body.append(K.table("IPOs listed in the last 24 months", [("Company", "l"), ("Segment", ""), ("Listed", ""), ("Issue price", ""), ("Listing day open", ""),
                                                                   ("Latest close", ""), ("Subscribed", "")], trs))
    else:
        body.append('<p class="muted">The IPO history is being gathered; listed issues show here once it is stored.</p>')
    with_open = sum(1 for r, _ in listed if (_perf(r, now) or {}).get("listing_change_pct") is not None)
    items = []
    if with_open:
        items.append(("How many IPOs opened above their issue price?",
                      f"Of the {with_open:,} issues here with a first-day opening price stored, {ups:,} opened above their issue price. A past listing says "
                      "nothing about the next one."))
    items.append(("Where do these figures come from?", "The issue price and the bids are from the exchanges' public-issue pages; the opening price and the "
                  "latest close are the exchanges' official prices. Nothing here is a forecast."))
    qa, ld = K.faq(items, "Questions about listed IPOs")
    body.append(qa)
    body.append(K.links([("/ipo/in", "IPOs open now and upcoming"), ("/market/in", "Market data today")], "More"))
    body.append(K.source(SOURCE, K.day(now.isoformat())))
    desc = (f"{len(listed):,} IPOs listed in India in the last 24 months: issue price, listing day opening price and latest close against the issue price, "
            "and subscription, main board and SME.")
    return K.page("IPOs listed in India in the last 24 months: listing gains", desc, site + "/ipo/in/listed", "".join(body), ld=[trail, *ld], src="ipo")


# ---------- routes ----------
def _now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("/ipo", include_in_schema=False)
@router.get("/ipo/", include_in_schema=False)
def ipo_root():
    return RedirectResponse("/ipo/in", status_code=301)


@router.get("/ipo/in", response_class=HTMLResponse)
def ipo_index():
    """The IPOs of India: open, upcoming, awaiting listing, listed lately and documents filed (seo208)."""
    page = K.kept("ipo:index", LIST_TTL, lambda: index_page(_now()))
    return HTMLResponse(page, headers=K.headers(LIST_TTL))


@router.get("/ipo/in/", include_in_schema=False)
def ipo_index_slash():
    return RedirectResponse("/ipo/in", status_code=301)


@router.get("/ipo/in/listed", response_class=HTMLResponse)
def ipo_listed():
    """Every Indian issue listed in the last 24 months, with how it listed (seo208)."""
    page = K.kept("ipo:listed", DONE_TTL, lambda: listed_page(_now()))
    return HTMLResponse(page, headers=K.headers(LIST_TTL))


@router.get("/ipo/{market}", include_in_schema=False)
def ipo_market(market: str):
    if market.lower() == "in":
        return RedirectResponse("/ipo/in", status_code=301)
    return HTMLResponse(K.missing("No IPO pages for that market", "StratLab's public IPO pages cover India's issues.", [("/ipo/in", "IPOs in India")]),
                        status_code=404)


@router.get("/ipo/in/{slug}", response_class=HTMLResponse)
def ipo_issue(slug: str, request: Request):
    """One Indian issue's public page (seo208). Another spelling of its address (capitals, a trailing slash, the app's id) goes to its one
    address; an issue StratLab doesn't hold is a 404."""
    want = slug.strip("/").lower()
    _live, rows, slugs = rows_and_slugs()
    rid = slugs.get(want)
    if rid is None:
        by_id = next((r for r in rows if r["id"] == want), None)          # /ipo/in/in-bonfig: the app's id
        if by_id:
            return RedirectResponse(path(by_id), status_code=301)
        moved = moved_to(want, rows, slugs)
        if moved:
            return RedirectResponse(moved, status_code=301)
        return HTMLResponse(K.missing("IPO not found", "StratLab doesn't hold an Indian public issue at this address. The list of IPOs has every "
                                      "issue open, upcoming or listed in the last 24 months.", [("/ipo/in", "IPOs in India"), ("/ipo/in/listed", "IPOs listed in the last 24 months")]),
                            status_code=404)
    if request.url.path != f"/ipo/in/{want}":
        return RedirectResponse(f"/ipo/in/{want}", status_code=301)
    row = next(r for r in rows if r["id"] == rid)
    now = _now()
    stage = I.stage_of(row, now)
    ttl = OPEN_TTL if stage in ("open", "upcoming", "closed") else DONE_TTL
    page = K.kept(f"ipo:{rid}:{stage}", ttl, lambda: issue_page(row, now))
    return HTMLResponse(page, headers=K.headers(ttl))


def latest_day(now: datetime | None = None) -> str:
    """The day the IPO lists last changed, for the sitemap index."""
    try:
        return str(I.load("IN").get("as_of") or "")[:10]
    except Exception:
        return ""


def sitemap_rows(site: str, now: datetime | None = None) -> list[tuple[str, str | None]]:
    """The IPO pages offered to search engines: the lists, and each issue upcoming, open, awaiting listing or listed (an issue with only a
    document filed, or withdrawn, is a page for a visitor but not listed), each with the newest day its facts changed."""
    now = now or _now()
    today = now.astimezone(I.IST).date().isoformat()
    live, rows, _slugs = rows_and_slugs()
    as_of = str(live.get("as_of") or "")[:10] or today
    out: list[tuple[str, str | None]] = [(site + "/ipo/in", as_of), (site + "/ipo/in/listed", as_of)]
    for r in rows:
        stage = I.stage_of(r, now)
        if stage not in PAGE_STAGES:
            continue
        perf = r.get("perf") if isinstance(r.get("perf"), dict) else {}
        sub = r.get("sub") if isinstance(r.get("sub"), dict) else {}
        days = [str(x)[:10] for x in (r.get("open"), r.get("close"), r.get("listing"), perf.get("latest_date"), str(sub.get("as_of") or "")[:10],
                                       str(r.get("detail_at") or "")[:10]) if x]
        days = [d for d in days if d <= today and len(d) == 10]
        out.append((site + path(r), max(days) if days else as_of))
    return out
