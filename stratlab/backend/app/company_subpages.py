"""seo208 (ideas207 A2): an Indian company's sub-pages, each answering one search on its own address:

- /stocks/in/<SYM>/dividends          "<company> dividend history": every dividend StratLab stores, its ex-date, record date and amount
- /stocks/in/<SYM>/shareholding       "<company> shareholding pattern": the latest quarter's promoters, FIIs, DIIs and public, and the named
                                      holders above 1%
- /stocks/in/<SYM>/results            "<company> results date": the next results date, the last eight quarters as reported
- /stocks/in/<SYM>/peers              "<company> peers": the largest companies of its industry beside it, with their key figures
- /stocks/in/<SYM>/corporate-actions  "<company> bonus and split history": bonus issues, splits, rights issues, buybacks and demergers

Each is drawn on the server from what StratLab already stores for the company's public page (its stored facts, the corporate-actions
history, the results calendar, the shareholding pattern and the screens' index): drawing one reads no source. A sub-page whose table would
be empty is not drawn: the address answers 404 with a link to the company's page (a redirect to the company's page would be a "soft 404"
to a search engine, which treats a redirect to a page that doesn't answer the query as a missing page anyway; a plain 404 says so at once
and drops the address cleanly), it is not linked from the company's page and it is not in the sitemap.

Plan gates follow the app's (plans.py "tables"): a visitor sees what a Free account sees: the latest quarter's shareholding (twelve
quarters and the chart are Basic), and the peers as the public company page already lists them, unsorted (sorting them is Basic)."""
from datetime import date, timedelta
from html import escape as e

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import db, half_years
from . import seo_kit as K
from . import stock_pages as sp
from .config import settings
from .profit_words import quarter_note

router = APIRouter(tags=["public pages"])
SUBS = ("dividends", "shareholding", "results", "peers", "corporate-actions")
LETTER = {"dividends": "d", "shareholding": "h", "results": "r", "peers": "p", "corporate-actions": "c"}
TITLE = {"dividends": "Dividends", "shareholding": "Shareholding", "results": "Results", "peers": "Peers", "corporate-actions": "Corporate actions"}
PEERS_MIN = 2                  # a peers page needs at least this many peers with figures
QUARTERS_MIN = 2               # a results page: at least two reported quarters, or a results date ahead
HOLDING_ROWS = (("promoters", "Promoters and promoter group"), ("fiis", "Foreign institutions (FIIs)"), ("diis", "Domestic institutions (DIIs)"),
                ("government", "Government"), ("public", "Public"), ("others", "Others"))
_wire: dict = {"facts": None}


def setup(facts) -> None:
    """`facts(region, symbol, company)`: a company's public page facts as served (main's stock page store), raising stock_pages.Busy when a
    build is due and can't be made now with nothing stored."""
    _wire["facts"] = facts


# ---------- the data, from the stores ----------
def actions(symbol: str) -> list[dict]:
    """The company's stored corporate actions (its history and the market calendar's rows), oldest first; nothing is read."""
    from . import corp_actions
    try:
        return corp_actions.actions_for("IN", symbol, None, fetch=False)
    except Exception:
        return []


def holding(f: dict | None) -> dict | None:
    """The latest quarter's shareholding as the stored page keeps it (facts "holding"), when it has a figure."""
    h = (f or {}).get("holding")
    if isinstance(h, dict) and h.get("quarter") and any(sp._num(h.get(k)) is not None for k, _ in HOLDING_ROWS):
        return h
    return None


def quarters(f: dict | None) -> list[dict]:
    return [q for q in ((f or {}).get("quarters") or []) if sp._num(q.get("sales")) is not None or sp._num(q.get("profit")) is not None]


def results_dates(symbol: str) -> dict:
    """{"next": the next results row or None, "past": [ISO days, newest first]} from the results calendar and its kept earlier days."""
    out: dict = {"next": None, "past": []}
    try:
        from . import results
        cal, mine = sp._calendar("IN", symbol)
        if mine:
            got = results.lookup("IN", symbol, cal={"rows": mine})
            out["next"] = got["next"]
            if got["last"]:
                out["past"].append(got["last"]["date"])
        past = _past_rows().get(symbol.upper()) or []
        out["past"] = sorted({*out["past"], *[str(d)[:10] for d in past if sp.ISO_DAY.match(str(d)[:10])]}, reverse=True)[:6]
    except Exception as ex:
        print("company sub-pages: results dates not read:", symbol, str(ex)[:120])
    return out


_past: dict = {"raw": None, "rows": {}}


def _past_rows() -> dict:
    """results:past:IN, parsed once per change of its stored text."""
    from . import results
    raw = db.get_setting(results.PAST_KEY + "IN")
    if raw != _past["raw"]:
        got = db.json_value(raw, {})
        _past.update(raw=raw, rows=got.get("rows") if isinstance(got.get("rows"), dict) else {})
    return _past["rows"]


def peer_rows(symbol: str, f: dict) -> tuple[dict | None, list[dict]]:
    """(the first list of related companies the company's page shows, ranked by market value, and its rows with the screens' figures)."""
    secs = sp.peer_sections("IN", symbol, f.get("industry") or [], sp.shown_cap(f))
    sec = next((s for s in secs if "by market value" in s["caption"]), None)
    if not sec:
        return None, []
    by = {r.get("symbol"): r for r in sp._sized("IN")}
    rows = [by[s] for s, _ in sec["rows"] if s in by and sp._row_cap("IN", by[s]) is not None]
    return sec, rows


def available(symbol: str, f: dict | None, acts: list[dict] | None = None) -> list[str]:
    """The sub-pages that have something to show for the company, in the order the pages link them."""
    if not f or not sp.has_content(f) or f.get("not_company"):
        return []
    acts = actions(symbol) if acts is None else acts
    out = []
    if any(a.get("kind") == "dividend" and sp._num(a.get("amount")) for a in acts):
        out.append("dividends")
    if holding(f):
        out.append("shareholding")
    if len(quarters(f)) >= QUARTERS_MIN:
        out.append("results")
    try:
        if len(peer_rows(symbol, f)[1]) >= PEERS_MIN:
            out.append("peers")
    except Exception:
        pass
    if any(a.get("kind") not in (None, "dividend") for a in acts):
        out.append("corporate-actions")
    return out


def letters(f: dict | None, acts: dict | None) -> str:
    """The sub-pages a stored page's own facts say it has (no peers: those follow the index), as letters for the sitemap's list: "dhrc"."""
    if not f or not sp.has_content(f):
        return ""
    a = acts or {}
    return "".join(x for x, ok in (("d", (a.get("div") or 0) > 0), ("h", holding(f) is not None), ("r", len(quarters(f)) >= QUARTERS_MIN),
                                    ("c", (a.get("other") or 0) > 0)) if ok)


def subpage_path(symbol: str, sub: str) -> str:
    return f"/stocks/in/{symbol}/{sub}"


def nav(symbol: str, name: str, have: list[str], current: str | None = None) -> str:
    """The links between a company's page and its sub-pages: the overview, then each sub-page that has something to show."""
    items = [(sp.path("IN", symbol), "Overview")] + [(subpage_path(symbol, s), TITLE[s]) for s in have]
    return ('<nav class="links" data-subpages aria-label="More on ' + e(name) + '">'
            + "".join(f'<a href="{e(h)}"' + (' aria-current="page"' if (current or "") == h else "") + f">{e(t)}</a>" for h, t in items) + "</nav>")


def company_nav_html(symbol: str, name: str, f: dict | None) -> str:
    """The company page's own block of links to its sub-pages (seo208); "" for none."""
    try:
        have = available(symbol, f)
    except Exception as ex:
        print("company sub-pages: links not worked out:", symbol, str(ex)[:120])
        return ""
    if not have:
        return ""
    return f"<h2>More on {e(name)}</h2>" + nav(symbol, name, have)


# ---------- drawing ----------
def _name(f: dict, co: dict, symbol: str) -> str:
    return sp.tidy_in_name(f.get("name") or co.get("name") or symbol) or symbol


def _frame(sub: str, symbol: str, name: str, f: dict, have: list[str], title: str, desc: str, h1: str, lede: str, body: list[str],
           items: list[tuple[str, str]], as_of: str, source: str) -> str:
    site = settings.PUBLIC_SITE_URL
    here = subpage_path(symbol, sub)
    line, trail = sp.company_crumbs("IN", symbol, name)
    _l, ld = K.crumbs([("Companies", "/stocks"), ("India", "/stocks/in"), (name, sp.path("IN", symbol)), (TITLE[sub], here)])
    crumbs = line.replace(f"{e(name)}</p>", f'<a href="{e(sp.path("IN", symbol))}">{e(name)}</a> › {e(TITLE[sub])}</p>', 1)
    qa, faq_ld = K.faq(items, f"Questions about {name}'s {TITLE[sub].lower()}")
    parts = [crumbs, f"<h1>{e(h1)}</h1>", f'<p class="lede">{lede}</p>', nav(symbol, name, have, here),
             *body, qa, K.source(source, as_of),
             f'<p class="small"><a href="{e(sp.path("IN", symbol))}">{e(name)} share price, financials and filings</a>. '
             f'<a href="/market/in">Market data today</a>.</p>']
    robots = "index,follow" if sp.indexable(f, sp.market_newest("IN")) else "noindex,follow"
    app = f"{site}/research/IN/{symbol}"
    return K.page(title, desc, site + here, "".join(parts), ld=[ld, *faq_ld], robots=robots, src="stock", sign_in=app)


def _kind_label(a: dict) -> str:
    return str(a.get("label") or a.get("kind") or "").strip() or "–"


def dividends_page(symbol: str, co: dict, f: dict, acts: list[dict], have: list[str]) -> str:
    name = _name(f, co, symbol)
    today = date.today().isoformat()
    divs = sorted((a for a in acts if a.get("kind") == "dividend" and sp._num(a.get("amount"))), key=lambda a: a["ex_date"], reverse=True)
    rows = [[(K.day(a["ex_date"]), a["ex_date"]), (K.day(a.get("record_date")) or "–", a.get("record_date") or ""),
             e(_kind_label(a)), (K.inr(a["amount"]), a["amount"])] for a in divs]
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    last12 = [a for a in divs if year_ago < a["ex_date"] <= today]
    ahead = sorted((a for a in divs if a["ex_date"] > today), key=lambda a: a["ex_date"])
    splits = [a for a in acts if a.get("kind") in ("split", "bonus") and divs and a["ex_date"] > divs[-1]["ex_date"]]
    body = []
    lede = (f"{e(name)} paid {len(divs)} dividend{'s' if len(divs) != 1 else ''} that StratLab stores, from {e(K.day(divs[-1]['ex_date']))} to "
            f"{e(K.day(divs[0]['ex_date']))}, each with its ex-date, record date and amount per share as the company announced it.")
    past = [a for a in divs if a["ex_date"] <= today]
    figs = [("Dividends in the last 12 months", f"{len(last12)}: {K.inr(sum(a['amount'] for a in last12))} a share in all" if last12 else "None"),
            ("Latest dividend", f"{K.inr(past[0]['amount'])} a share, ex-date {K.day(past[0]['ex_date'])}" if past else ""),
            ("Next ex-date", f"{K.day(ahead[0]['ex_date'])}: {K.inr(ahead[0]['amount'])} a share" if ahead else ""),
            ("Special dividends, not in the yield", sp.div_rules.apart_words(f)),
            ("Dividends before the split", sp.div_rules.parted_words(f)),
            ("Dividend yield", sp._pct(sp.shown_yield(f)) + (f" at the close of {K.day(f.get('price_at'))}" if f.get("price_at") else "") if sp.shown_yield(f) is not None else "")]
    body.append(K.facts_list(figs))
    body.append("<h2>Dividend history</h2>" + K.table(f"{name} dividends", [("Ex-date", "l"), ("Record date", ""), ("Type", ""), ("Amount a share", "")], rows))
    note = "Amounts are per share as announced, before any later split or bonus."
    if splits:
        note += " " + "; ".join(f"A {e(str(a.get('short') or a.get('label') or a['kind']))} went ex on {e(K.day(a['ex_date']))}" for a in splits[:3]) + \
                ": amounts before it are per share of the time, not of today's shares."
    body.append(f'<p class="small muted">{note} The dividend yield is the regular dividends with an ex-date in the year to the last close, over that close; a special dividend, a one-off, is left out.</p>')
    items = [(f"Does {name} pay a dividend?", f"Yes: StratLab stores {len(divs)} dividend{'s' if len(divs) != 1 else ''} from {name} since {K.day(divs[-1]['ex_date'])}"
              + (f", {len(last12)} of them in the last 12 months." if last12 else ", none in the last 12 months."))]
    if past:
        a = past[0]
        items.append((f"What was {name}'s last dividend?", f"{_kind_label(a)} of {K.inr(a['amount'])} a share, ex-date {K.day(a['ex_date'])}"
                      + (f", record date {K.day(a['record_date'])}." if a.get("record_date") else ".")))
    if ahead:
        a = ahead[0]
        items.append((f"When is {name}'s next ex-dividend date?", f"{K.day(a['ex_date'])}, for a {_kind_label(a).lower()} of {K.inr(a['amount'])} a share. "
                      "Shares bought on or after the ex-date don't get it."))
    if sp.shown_yield(f) is not None:
        items.append((f"What is {name}'s dividend yield?", f"{sp._pct(sp.shown_yield(f))} at the close of {K.day(f.get('price_at'))}: the regular dividends with an ex-date "
                      "in the year to that close, over the close." + (f" It leaves out {apart}." if (apart := sp.div_rules.apart_words(f)) else "")
                      + (f" {parted}." if (parted := sp.div_rules.parted_words(f)) else "")))
    title = f"{name} ({symbol}) dividend history: ex-dates and amounts"
    desc = (f"{name} dividends: {len(divs)} stored, the latest {K.inr(divs[0]['amount'])} a share with ex-date {K.day(divs[0]['ex_date'])}"
            + (f"; dividend yield {sp._pct(sp.shown_yield(f))}" if sp.shown_yield(f) is not None else "") + ". Ex-dates, record dates and amounts.")
    return _frame("dividends", symbol, name, f, have, title, desc, f"{name} dividend history", lede, body, items, K.day(today),
                  "the exchange's corporate actions list, as the company announced each dividend")


def shareholding_page(symbol: str, co: dict, f: dict, have: list[str]) -> str:
    name = _name(f, co, symbol)
    h = holding(f) or {}
    q = str(h.get("quarter") or "")
    rows = [[e(label), (sp._pct(h.get(k)), sp._num(h.get(k)))] for k, label in HOLDING_ROWS if sp._num(h.get(k)) is not None]
    body = ["<h2>Who owns the shares</h2>" + K.table(f"{name} shareholding, {q}", [("Holder", "l"), ("Share of all shares", "")], rows, sort=False)]
    if sp._num(h.get("shareholders")):
        body.append(f'<p>{e(name)} had {K.count(h["shareholders"])} shareholders at the end of {e(q)}.</p>')
    holders = None
    try:
        from . import shareholders
        holders = shareholders.company_view(symbol)
    except Exception as ex:
        print("company sub-pages: holders not read:", symbol, str(ex)[:120])
    if holders and holders.get("holders"):
        trs = []
        for x in holders["holders"][:25]:
            ch = x.get("change")
            trs.append([e(str(x.get("name") or "")), "Promoter group" if x.get("group") == "promoter" else "Public",
                        (sp._pct(x.get("pct")), sp._num(x.get("pct"))), e(str(ch)) if isinstance(ch, str) else "–"])
        body.append(f"<h2>Named holders above 1%</h2><p class=\"small muted\">From the shareholding pattern for the quarter ended "
                    f"{e(K.day(holders.get('quarter')))}, as filed with the exchange.</p>"
                    + K.table(f"{name}'s named holders above 1%", [("Holder", "l"), ("Group", ""), ("Share", ""), ("Since the quarter before", "")], trs))
    site = settings.PUBLIC_SITE_URL
    body.append(f'<div class="card signin" data-signin><p><b>Twelve quarters of shareholding</b> and the chart of who owns {e(name)} over time are on '
                f'StratLab\'s Basic plan.</p><a class="btn" href="{e(site)}/research/IN/{e(symbol)}#co-holding">Sign in to see twelve quarters</a></div>')
    lede = f"Who owned {e(name)}'s shares at the end of {e(q)}: promoters, foreign and domestic institutions, the government and the public, as the company filed it."
    items = []
    if sp._num(h.get("promoters")) is not None:
        items.append((f"What is the promoter holding in {name}?", f"Promoters and the promoter group held {sp._pct(h['promoters'])} of {name}'s shares at the end of {q}."))
    inst = [(label, h.get(k)) for k, label in HOLDING_ROWS[1:3] if sp._num(h.get(k)) is not None]
    if inst:
        items.append((f"What share of {name} do FIIs and DIIs own?", " and ".join(f"{label} {sp._pct(v)}" for label, v in inst) + f" at the end of {q}."))
    if sp._num(h.get("shareholders")):
        items.append((f"How many shareholders does {name} have?", f"{K.count(h['shareholders'])} at the end of {q}, as the company's shareholding pattern counts them."))
    if holders and holders.get("holders"):
        top = sorted(holders["holders"], key=lambda x: -(sp._num(x.get("pct")) or 0))[:3]
        items.append((f"Who are {name}'s largest shareholders?", "; ".join(f"{x['name']} {sp._pct(x.get('pct'))}" for x in top)
                      + f", in the pattern for the quarter ended {K.day(holders.get('quarter'))}."))
    title = f"{name} ({symbol}) shareholding pattern: promoters, FII and DII holding"
    desc = (f"{name} shareholding pattern, {q}: " + ", ".join(f"{label.split(' (')[0].lower()} {sp._pct(h.get(k))}" for k, label in HOLDING_ROWS[:3]
                                                             if sp._num(h.get(k)) is not None)
            + (f"; {K.count(h['shareholders'])} shareholders" if sp._num(h.get("shareholders")) else "") + ".")
    return _frame("shareholding", symbol, name, f, have, title, desc, f"{name} shareholding pattern", lede, body, items, q,
                  "the company's quarterly shareholding pattern filed with the exchange")


def results_page(symbol: str, co: dict, f: dict, have: list[str]) -> str:
    from . import results
    name = _name(f, co, symbol)
    qs = quarters(f)
    dates = results_dates(symbol)
    nxt = dates["next"]
    body = []
    figs = []
    if nxt:
        when = results.WHEN.get(nxt.get("when") or "")
        figs.append(("Next results", K.day(nxt["date"]) + (f", {when}" if when else "")))
    if dates["past"]:
        figs.append(("Last results day", K.day(dates["past"][0])))
    said = sp.quarter_said(f)
    per = half_years.word(half_years.per(f))
    by = "half-yearly" if per != "quarter" else "quarterly"
    body.append(K.facts_list(figs))
    if said:
        body.append(f"<p>{e(said)} As the company reported them.</p>")
    unit = str(f.get("unit") or "₹ crore")
    if qs:
        trs = []
        digits = sp.small_digits(*[q.get(k) for q in qs for k in ("sales", "profit")])
        amount = lambda v: sp._amount({"region": "IN"}, v, digits)      # noqa: E731
        for q in reversed(qs):
            sales, profit = sp._num(q.get("sales")), sp._num(q.get("profit"))
            margin = profit / sales * 100 if sales and profit is not None and sales > 0 else None
            trs.append([e(str(q.get("quarter") or "")), (amount(sales), sales if sales is not None else -1e18), (amount(profit), profit if profit is not None else -1e18),
                        (sp._pct(margin) if margin is not None and abs(margin) <= sp.EXTREME else "–", margin if margin is not None else -1e9),
                        (K.change(q.get("sales_yoy")) if sp._num(q.get("sales_yoy")) is not None else "–", sp._num(q.get("sales_yoy")) if sp._num(q.get("sales_yoy")) is not None else -1e9)])
        body.append(f"<h2>{by.capitalize()} results</h2><p class=\"small muted\">{e(unit)}, as the company reported each {per}. Newest first. "
                    f"{e(quarter_note('IN', f.get('basis')))}</p>" + K.table(f"{name} {by} results", [(per.capitalize(), "l"), ("Revenue", ""), ("Net profit", ""), ("Net margin", ""),
                                                                                    ("Revenue against a year before", "")], trs))
    if dates["past"][1:]:
        body.append("<h2>Earlier results days</h2><p>" + e(", ".join(K.day(d) for d in dates["past"])) + ".</p>")
    lede = (f"When {e(name)} reports next, and its last {len(qs)} {per}s' revenue and net profit as reported." if qs else
            f"When {e(name)} reports next.")
    items = []
    if nxt:
        when = results.WHEN.get(nxt.get("when") or "")
        purpose = K.clean(nxt.get("purpose"))
        items.append((f"When is {name}'s next results date?", f"{K.day(nxt['date'])}" + (f", {when}" if when else "")
                      + (f" (the exchange's notice: {purpose})" if purpose else "") + ". Dates are as the company announced them."))
    if said:
        items.append((f"How did {name}'s latest {per} compare with a year before?", f"{said} As the company reported them."))
    if qs:
        q = qs[-1]
        items.append((f"What was {name}'s revenue and profit in its latest {per}?",
                      f"In the {per} to {q.get('quarter')}, revenue was {sp._amount({'region': 'IN'}, q.get('sales'), sp.small_digits(q.get('sales'), q.get('profit')))} {unit} and net profit "
                      f"{sp._amount({'region': 'IN'}, q.get('profit'), sp.small_digits(q.get('sales'), q.get('profit')))} {unit}."))
    title = f"{name} ({symbol}) results: date and {by} results"
    desc = ((f"{name}'s next results: {K.day(nxt['date'])}. " if nxt else "") +
            (f"Revenue and net profit for its last {len(qs)} {per}s, as reported, with margins and the change from a year before." if qs else ""))
    return _frame("results", symbol, name, f, have, title, desc, f"{name} {by} results", lede, body, items,
                  K.day((f.get("built_at") or "")[:10]) or K.day(date.today().isoformat()),
                  "the company's reported results and the exchange's board-meeting notices")


def peers_page(symbol: str, co: dict, f: dict, have: list[str]) -> str:
    name = _name(f, co, symbol)
    sec, rows = peer_rows(symbol, f)
    own = {"symbol": symbol, "name": name, "market_cap": sp.shown_cap(f), "pe": sp.shown_pe(f), "roe": sp.shown_roe(f), "net_margin": f.get("net_margin"),
           "div_yield": sp.shown_yield(f), "sales_cagr_3y": (f.get("growth") or {}).get("sales_cagr_3y")}

    def cells(r, me=False):
        cap = sp._row_cap("IN", r) if not me else r["market_cap"]
        pe = sp._num(r.get("pe"))
        label = (f'<strong>{e(name)}</strong>' if me else f'<a href="{e(sp.path("IN", r["symbol"]))}">{e(sp.tidy_in_name(r.get("name")) or r["symbol"])}</a>')
        return [f'{label} <span class="muted">{e(r["symbol"])}</span>', sp.cap_text({"region": "IN", "currency": "INR", "market_cap": cap}),
                sp._fmt(pe, 1) if pe and pe > 0 else "–", sp._pct(r.get("roe")), sp._pct(r.get("net_margin")),
                sp._pct(r.get("sales_cagr_3y")), sp._pct(r.get("div_yield"))]
    trs = [cells(own, True)] + [cells(r) for r in rows]
    ind = sec["caption"] if sec else ""
    body = [f"<h2>{e(sec['title'] if sec else 'Peers')}</h2><p class=\"small muted\">{e(ind)} Market value and P/E at the last close; return on equity, net "
            "margin and revenue growth from each company's latest reported year.</p>"
            + K.table(f"{name} and its peers", [("Company", "l"), ("Market value", ""), ("P/E", ""), ("Return on equity", ""), ("Net margin", ""),
                                               ("Revenue growth a year, 3 years", ""), ("Dividend yield", "")], trs, sort=False)]
    site = settings.PUBLIC_SITE_URL
    body.append(f'<div class="card signin" data-signin><p><b>Sorting the peers</b>, ten of them beside the company in its full analysis and the peers as a CSV are on '
                f'StratLab\'s Basic and Pro plans.</p><a class="btn" href="{e(site)}/research/IN/{e(symbol)}#co-peers">Sign in to compare peers</a></div>')
    rank = sp.industry_rank("IN", symbol, f)
    where = "its wider sector" if sec and sec["title"] == "Same sector" else "its industry"
    items = [(f"Who are {name}'s peers?", f"The largest companies in {where} by market value: "
              + ", ".join(sp.tidy_in_name(r.get("name")) or r["symbol"] for r in rows[:6]) + ".")]
    if rank:
        place, n, indname = rank
        items.append((f"How large is {name} in its industry?", f"By market value at the last close, {name} is the {(sp.ordinal(place) + ' ') if place > 1 else ''}"
                      f"largest of the {n:,} companies in {indname} whose market value passed StratLab's checks against their reported figures."))
    lede = f"{e(name)} beside the largest companies of {where}: market value, P/E, return on equity, net margin, revenue growth and dividend yield."
    title = f"{name} ({symbol}) peers and competitors: market value and P/E compared"
    desc = f"{name} compared with its peers: " + ", ".join(sp.tidy_in_name(r.get("name")) or r["symbol"] for r in rows[:5]) + ". Market value, P/E, ROE and margins."
    return _frame("peers", symbol, name, f, have, title, desc, f"{name} peers and competitors", lede, body, items, K.day(f.get("price_at")) or K.day(date.today().isoformat()),
                  "each company's reported results and exchange closing prices, from StratLab's company pages")


def actions_page(symbol: str, co: dict, f: dict, acts: list[dict], have: list[str]) -> str:
    name = _name(f, co, symbol)
    rows_all = sorted(acts, key=lambda a: a["ex_date"], reverse=True)
    others = [a for a in rows_all if a.get("kind") != "dividend"]
    divs = [a for a in rows_all if a.get("kind") == "dividend"]
    trs = [[(K.day(a["ex_date"]), a["ex_date"]), e(str(a.get("kind") or "").title()), e(str(a.get("text") or a.get("label") or "")),
            (K.day(a.get("record_date")) or "–", a.get("record_date") or "")] for a in others]
    body = ["<h2>Bonus issues, splits and other actions</h2>" + K.table(f"{name} corporate actions", [("Ex-date", "l"), ("Kind", ""), ("Action", "l"), ("Record date", "")], trs)]
    if divs:
        body.append(f'<p>{e(name)} also paid {len(divs)} dividend{"s" if len(divs) != 1 else ""} in the same years: see <a href="{e(subpage_path(symbol, "dividends"))}">'
                    f"{e(name)}'s dividend history</a>.</p>")
    body.append('<p class="small muted">StratLab keeps every bonus issue and split of any age, and other actions of the last three years.</p>')
    kinds = {}
    for a in others:
        kinds.setdefault(a["kind"], []).append(a)
    items = []
    if kinds.get("bonus"):
        b = kinds["bonus"]
        items.append((f"Has {name} issued bonus shares?", f"Yes: " + "; ".join(f"{a.get('text') or a.get('label')} (ex-date {K.day(a['ex_date'])})" for a in b[:4]) + "."))
    if kinds.get("split"):
        s_ = kinds["split"]
        items.append((f"Has {name} split its shares?", "; ".join(f"{a.get('text') or a.get('label')} (ex-date {K.day(a['ex_date'])})" for a in s_[:4]) + "."))
    if kinds.get("buyback"):
        items.append((f"Has {name} bought back shares?", "; ".join(f"{a.get('text') or 'Buyback'} (ex-date {K.day(a['ex_date'])})" for a in kinds["buyback"][:4]) + "."))
    if kinds.get("rights"):
        items.append((f"Has {name} made a rights issue?", "; ".join(f"{a.get('text') or 'Rights issue'} (ex-date {K.day(a['ex_date'])})" for a in kinds["rights"][:4]) + "."))
    named = ", ".join(sorted({str(a.get("kind")) for a in others}))
    lede = f"{e(name)}'s bonus issues, splits, rights issues, buybacks and demergers, with each one's ex-date and record date, as the company announced them."
    title = f"{name} ({symbol}) bonus, split and corporate action history"
    desc = f"{name} corporate actions: {len(others)} stored ({named}), the latest on {K.day(others[0]['ex_date'])}. Ex-dates, record dates and ratios."
    return _frame("corporate-actions", symbol, name, f, have, title, desc, f"{name} bonus, split and corporate action history", lede, body, items, K.day(date.today().isoformat()),
                  "the exchange's corporate actions list, as the company announced each action")


# ---------- the routes ----------
def _missing(symbol: str | None, name: str | None, sub: str) -> HTMLResponse:
    back = ([(sp.path("IN", symbol), f"{name or symbol}: share price, financials and filings")] if symbol else []) + [("/stocks/in", "Indian companies A to Z")]
    what = TITLE.get(sub, "This page").lower()
    text = (f"StratLab stores no {what} for {name or symbol} to show." if symbol else "No company page at this address.")
    return HTMLResponse(K.missing(f"No {what} page" if symbol else "Company not found", text, back), status_code=404)


def serve(request: Request, region: str, symbol: str, sub: str):
    r = sp.REGIONS.get(region.lower())
    if r != "IN":
        return _missing(None, None, sub)
    hit = sp.find(r, symbol) if len(symbol) <= 20 else None
    if not hit:
        if sp.list_degraded(r):
            return HTMLResponse(sp.list_busy_page(r, symbol), status_code=503, headers=sp.LIST_BUSY_HEADERS)
        new = sp.renamed_to(r, symbol) if len(symbol) <= 20 else None
        if new:                         # a ticker renamed since: the same page of the company now
            return RedirectResponse(subpage_path(new, sub), status_code=301)
        return _missing(None, None, sub)
    sym, co = hit
    if region != region.lower() or symbol != sym:
        return RedirectResponse(subpage_path(sym, sub), status_code=301)
    seen = sp.crawler_visit(request.headers.get("user-agent"))
    try:
        f = _wire["facts"](r, sym, co) if _wire["facts"] else None
    except sp.Busy:
        return HTMLResponse(sp.busy_page(r, sym, co.get("name")), status_code=503, headers={"Retry-After": "600", "Cache-Control": "no-store"})
    finally:
        sp._crawler_visit.reset(seen)
    name = _name(f or {}, co, sym)
    if not f or not sp.has_content(f) or f.get("not_company"):
        return _missing(sym, name, sub)

    def build():
        acts = actions(sym)
        have = available(sym, f, acts)
        if sub not in have:
            return ""
        if sub == "dividends":
            return dividends_page(sym, co, f, acts, have)
        if sub == "shareholding":
            return shareholding_page(sym, co, f, have)
        if sub == "results":
            return results_page(sym, co, f, have)
        if sub == "peers":
            return peers_page(sym, co, f, have)
        return actions_page(sym, co, f, acts, have)
    key = f"sub:{sym}:{sub}:{f.get('built_at')}:{f.get('price_at')}"
    with sp.market_lists(r) as whole:           # as the company's own page: made without the market's lists before they are in memory, not kept
        if whole:
            page = K.kept(key, sp.html_ttl(r), build)
        elif sub == "peers":                    # this page is that list: it says it is being prepared and loads itself again
            return HTMLResponse(sp.busy_page(r, sym, co.get("name")), status_code=503, headers={"Retry-After": "60", "Cache-Control": "no-store"})
        else:
            page, f = build(), {**f, "without_lists": True}
    if not page:
        # nothing stored for this page (no peers, no dividends): the company's own page, which has what there is. An hour in a browser's
        # store, so the page is found again once there is something to show
        return RedirectResponse(sp.path(r, sym), status_code=301, headers={"Cache-Control": "public, max-age=3600"})
    return HTMLResponse(page, headers={"Cache-Control": sp.cache_control(r, f)})


def _route(sub: str):
    def handler(request: Request, region: str, symbol: str):
        return serve(request, region, symbol, sub)
    handler.__name__ = f"company_{sub.replace('-', '_')}"
    handler.__doc__ = f"An Indian company's {TITLE[sub].lower()} page (seo208): drawn from stored data; 404 when there is nothing to show."
    return handler


for _s in SUBS:
    router.add_api_route(f"/stocks/{{region}}/{{symbol}}/{_s}", _route(_s), methods=["GET"], response_class=HTMLResponse)


# ---------- the sitemap ----------
SITEMAP_COMPANIES = 1000       # ideas207 A2 "ship them in the sitemap in steps": the first step lists the sub-pages of the 1,000 largest
                               # companies with full figures (the company sitemaps' own order); raise it once Search Console shows them indexed


def sitemap_rows(site: str) -> list[tuple[str, str | None]]:
    """The sub-pages of the first SITEMAP_COMPANIES companies in the company sitemaps' order, each that the screens' last gathering found
    something for (BUILT_KEY "subs", from each stored page's facts) and the peers where the index has enough of them; each with its
    company's content day (the company page's lastmod)."""
    region = "IN"
    known: dict = {}
    syms, days, listed_day = sp._stock_known(region, known)
    subs = ((sp._setting(sp.BUILT_KEY + region) or {}).get("subs") or {})
    try:
        view = sp._sized_view(region)
        own = view["own"]
        ind = view["ind"]
    except Exception:
        own, ind = {}, {}
    out: list[tuple[str, str | None]] = []
    for s in syms[:SITEMAP_COMPANIES]:
        have = str(subs.get(s) or "")
        row = own.get(s) or {}
        group = ind.get(str(row.get("industry") or "").lower(), []) if row.get("industry") else []
        if len([x for x in group if x.get("symbol") != s]) >= PEERS_MIN:
            have += "p"
        for sub in SUBS:
            if LETTER[sub] in have:
                out.append((site + subpage_path(s, sub), days.get(s) or listed_day))
    return out
