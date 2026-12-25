"""seo208 (ideas207 A3): public daily market pages for India, one fixed address each, searched every trading day:

  /market/in                    the hub: today's figure from each page below, and the IPOs and the movers
  /market/in/fo-ban-list        the F&O ban list today, entries and exits of the last sessions, and the stocks close to the ban
  /market/in/fii-dii            FII and DII buying and selling in the cash market, the latest session
  /market/in/india-vix          India VIX: the latest close, the last 30 sessions and where it sits in its year
  /market/in/52-week-high       52-week highs and lows at the last close (the top five of each, as the public movers page shows)
  /market/in/results-calendar   the companies reporting results this week and next
  /market/in/ex-dividend        the dividends going ex this week and next
  /market/in/bulk-block-deals   the bulk and block deals of the latest session the exchange published

Each is drawn from what StratLab's own jobs already store (the surveillance lists, the stock futures desk, the positioning job's cash numbers,
the India VIX history, the breadth run's 52-week marks, the results and corporate-actions calendars, the deals job's days): no page fetches
anything and nothing new runs on a timer. The date is in each title and an "as of" line under it. Plan gates follow the app's: today's cash
flows are for everyone (their history is Basic), the movers' top five are for everyone (every row is Basic); the rest are free lists."""
from datetime import date, datetime, timedelta, timezone
from html import escape as e
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from . import db
from . import seo_kit as K
from . import stock_pages as sp
from .config import settings

router = APIRouter(tags=["public pages"])
IST = ZoneInfo("Asia/Kolkata")
TTL = 600                      # a drawn page is kept ten minutes: every list it reads changes once or twice a day
VIX_DAYS = 30
BAN_DAYS = 10                  # sessions of F&O ban entries and exits shown
NEAR_BAN = 80.0                # MWPL use from which a stock is listed as close to the ban (the exchange lifts a ban below 80%)
AHEAD_DAYS = 14                # results and ex-dates: this week and next
DEALS_BACK = 7                 # days looked back for the latest stored day of deals
DEALS_SHOWN = 60
PAGES = ("market-data", "fo-ban-list", "fii-dii", "india-vix", "52-week-high", "results-calendar", "ex-dividend", "bulk-block-deals")
NAMES = {"fo-ban-list": "F&O ban list", "fii-dii": "FII and DII data", "india-vix": "India VIX", "52-week-high": "52-week highs",
         "results-calendar": "Results calendar", "ex-dividend": "Ex-dividend dates", "bulk-block-deals": "Bulk and block deals"}


def today() -> date:
    return datetime.now(IST).date()


def _company(sym: str) -> tuple[str, str]:
    """(the company cell, its sort text): the name linked to its public page where it has one."""
    try:
        co = sp.companies("IN").get(sym)
    except Exception:
        co = None
    name = sp.tidy_in_name((co or {}).get("name")) or sym
    same = name.replace(" ", "").upper() == sym.upper()
    label = e(sym) if same else f'{e(name)} <span class="muted">{e(sym)}</span>'
    return (f'<a href="{e(sp.path("IN", sym))}">{label}</a>' if co else label, name.lower())


def path(slug: str) -> str:
    return "/market/in" if slug == "market-data" else f"/market/in/{slug}"


class Page:
    """What a daily page says: built by one of the functions below, drawn by `draw`."""

    def __init__(self, slug: str, title: str, h1: str, lede: str, body: list[str], items: list[tuple[str, str]], as_of: str | None, source: str,
                 desc: str, summary: str, has_data: bool = True):
        self.slug, self.title, self.h1, self.lede, self.body, self.items = slug, title, h1, lede, body, items
        self.as_of, self.source, self.desc, self.summary, self.has_data = as_of, source, desc, summary, has_data

    def day(self) -> str | None:
        """The ISO day of its data ("as of"), for the sitemap's lastmod."""
        try:
            return datetime.strptime(str(self.as_of or ""), "%d %b %Y").date().isoformat()
        except ValueError:
            return None


# ---------- the pages ----------
def fo_ban() -> Page:
    from . import surveillance
    st = surveillance.load()
    part = st.get("fo_ban") or {}
    syms = sorted(((part.get("rows") or {}).get("symbols") or [])) if isinstance(part.get("rows"), dict) else []
    as_of = str(part.get("as_of") or part.get("checked") or "")[:10] or None
    has = bool(part.get("checked") or part.get("as_of"))
    when = K.day(as_of) if as_of else ""
    body = []
    if syms:
        rows = [[_company(s)] for s in syms]
        body.append(f"<h2>In the ban period{(' on ' + e(when)) if when else ''}</h2>" + K.table("Stocks in the F&O ban period", [("Company", "l")], rows))
    elif has:
        body.append(f"<p><b>No stock is in the F&O ban period{(' on ' + e(when)) if when else ''}.</b></p>")
    near = []
    try:
        from . import stock_futures
        got = stock_futures.DESK.store.latest()
        if got:
            for s, r in (got[1].get("rows") or {}).items():
                m = sp._num(r.get("m"))
                if m is not None and m >= NEAR_BAN and s not in syms:
                    near.append((s, m, bool(r.get("ban"))))
            near_day = got[0]
    except Exception as ex:
        print("daily pages: stock futures not read:", str(ex)[:120])
    if near:
        near.sort(key=lambda x: -x[1])
        rows = [[_company(s), (f"{m:,.1f}%", m), "Yes" if b else "–"] for s, m, b in near]
        body.append(f"<h2>Close to the ban</h2><p class=\"small muted\">F&O stocks whose open interest was at {NEAR_BAN:.0f}% or more of the market-wide "
                    f"position limit on {e(K.day(near_day))}. A stock enters the ban above 95%.</p>"
                    + K.table("F&O stocks close to the ban", [("Company", "l"), ("Use of the market-wide limit", ""), ("In the ban for the next session", "")], rows))
    changes = []
    try:
        log = db.json_value(db.get_setting(surveillance.CHANGES_KEY), [])
        changes = [c for c in log if isinstance(c, dict) and c.get("list") == "fo_ban"]
    except Exception:
        pass
    days = sorted({str(c.get("day") or "")[:10] for c in changes}, reverse=True)[:BAN_DAYS]
    if days:
        rows = []
        for d in days:
            went_in = sorted(c["symbol"] for c in changes if c.get("day") == d and c.get("now"))
            went_out = sorted(c["symbol"] for c in changes if c.get("day") == d and not c.get("now"))
            rows.append([(K.day(d), d), ", ".join(went_in) or "–", ", ".join(went_out) or "–"])
        body.append("<h2>Entries and exits</h2><p class=\"small muted\">The stocks that entered or left the ban on each of the last days the list changed.</p>"
                    + K.table("F&O ban entries and exits", [("Day", "l"), ("Entered the ban", "l"), ("Left the ban", "l")], rows))
    body.append(f'<p class="note">{e(surveillance.ABOUT["fo_ban"])}</p>')
    items = [("Which stocks are in the F&O ban today?",
              (f"On {when}: " + ", ".join(syms) + "." if syms else f"No stock was in the F&O ban period on {when}.") if when else "The list hasn't been read yet."),
             ("What does the F&O ban mean?", surveillance.ABOUT["fo_ban"])]
    if near:
        items.append(("Which stocks are close to the F&O ban?", ", ".join(f"{s} ({m:,.1f}%)" for s, m, _ in near[:8]) + f" of the market-wide position limit, on {K.day(near_day)}."))
    head = f"F&O ban list today: {when}" if when else "F&O ban list today"
    summary = (f"{len(syms)} stock{'s' if len(syms) != 1 else ''} in the ban" if syms else "No stock in the ban") if has else "Not read yet"
    return Page("fo-ban-list", head, "F&O ban list today", f"The stocks in the futures and options ban period on NSE{(' on ' + e(when)) if when else ''}, the ones "
                "close to it, and the entries and exits of the last sessions.", body, items, when, "NSE's F&O ban list and its combined open interest file",
                f"F&O ban list for {when}: " + (", ".join(syms[:8]) if syms else "no stock in the ban") + ". Stocks near the market-wide position limit, and entries and exits.",
                summary, has)


def fii_dii() -> Page:
    from . import positioning
    got = positioning.latest("cash", need="fii")
    body, items = [], []
    day, v = (got if got else (None, {}))
    when = K.day(day)
    site = settings.PUBLIC_SITE_URL
    if got:
        rows = []
        for key, label in (("fii", "FII / FPI"), ("dii", "DII")):
            x = v.get(key) or {}
            rows.append([label, K.crore(x.get("buy")), K.crore(x.get("sell")), f'<span data-dir="{K.direction(x.get("net"))}">{K.crore(x.get("net"))}</span>'
                         + (f'<br><span class="muted">{e(K.usd_of_crore(x.get("net")).strip(" ()"))}</span>' if K.usd_of_crore(x.get("net")) else "")])
        body.append(f"<h2>Cash market, {e(when)}</h2>" + K.table(f"FII and DII cash market activity on {when}", [("Who", "l"), ("Bought", ""), ("Sold", ""), ("Net", "")],
                                                                rows, sort=False))
        if K.fx_line():
            body.append(f'<p class="small muted">{e(K.fx_line())}</p>')
        body.append('<p class="small muted">The exchange\'s provisional figures for the day, in ₹ crore, published each evening. A net figure is what '
                    'was bought less what was sold; it says nothing about what comes next.</p>')
        fii, dii = (v.get("fii") or {}).get("net"), (v.get("dii") or {}).get("net")
        items.append((f"What was the FII and DII data on {when}?",
                      f"FIIs (FPIs) were net {'buyers' if (fii or 0) > 0 else 'sellers'} of {K.crore(abs(fii or 0))} and DIIs net "
                      f"{'buyers' if (dii or 0) > 0 else 'sellers'} of {K.crore(abs(dii or 0))} in the cash market, by the exchange's provisional figures."))
    else:
        body.append('<p class="muted">The cash-market figures fill in after the exchange publishes them, each evening after the close.</p>')
    body.append(f'<div class="card signin" data-signin><p><b>The daily history and charts</b> of FII and DII flows, and the derivatives positions of '
                f'clients, FIIs, DIIs and prop desks, are in the app (the history is on the Basic plan).</p>'
                f'<a class="btn" href="{e(site)}/trade/positioning">Sign in for the history</a></div>')
    items.append(("What are FIIs and DIIs?", "FIIs (foreign institutional investors, now FPIs) are investors outside India such as foreign funds; DIIs "
                  "(domestic institutional investors) are Indian mutual funds, insurers, banks and pension funds."))
    net = lambda k: (v.get(k) or {}).get("net")      # noqa: E731
    summary = f"FII {K.crore(net('fii'), 0)}, DII {K.crore(net('dii'), 0)} net" if got else "Not published yet"
    return Page("fii-dii", f"FII DII data today: {when}" if when else "FII DII data today", "FII and DII data today",
                f"Foreign and domestic institutions' buying and selling in India's cash market{(' on ' + e(when)) if when else ''}, by the exchange's provisional figures.",
                body, items, when, "the exchange's provisional FII/FPI and DII cash-market figures",
                (f"FII DII data for {when}: FIIs net {K.crore(net('fii'))}, DIIs net {K.crore(net('dii'))} in the cash market." if got else
                 "FII and DII buying and selling in India's cash market, by the exchange's provisional figures."), summary, bool(got))


def india_vix() -> Page:
    from . import vix
    t = today()
    rows = vix.daily((t - timedelta(days=400)).isoformat(), t)
    body, items = [], []
    if rows:
        last_day, last = rows[-1]
        close = last[3]
        prev = rows[-2][1][3] if len(rows) > 1 else None
        chg = (close / prev - 1) * 100 if close and prev else None
        year = [v[3] for d, v in rows if d > (date.fromisoformat(last_day) - timedelta(days=365)).isoformat() and v[3]]
        pc = vix.percentile(close, year[:-1])
        when = K.day(last_day)
        figs = [("Close", f"{close:,.2f}"), ("Change on the day", K.change(chg) if chg is not None else ""),
                ("Day's range", f"{last[2]:,.2f} to {last[1]:,.2f}" if last[1] and last[2] else ""),
                ("52-week range", f"{min(year):,.2f} to {max(year):,.2f}" if year else ""),
                ("Where it sits in the year", f"Above {pc['percentile']:.0f}% of the year's closes" if pc.get("percentile") is not None else "")]
        body.append(K.facts_list(figs))
        trs = []
        recent = rows[-VIX_DAYS:]
        for i, (d, v) in enumerate(reversed(recent)):
            k = len(recent) - 1 - i
            before = recent[k - 1][1][3] if k > 0 else None
            c = (v[3] / before - 1) * 100 if v[3] and before else None
            trs.append([(K.day(d), d), (f"{v[3]:,.2f}", v[3]), (K.change(c) if c is not None else "–", c if c is not None else 0),
                        (f"{v[2]:,.2f}", v[2]), (f"{v[1]:,.2f}", v[1])])
        # five short columns: a plain table on a phone too (thirty cards of five lines each would run on for many screens)
        body.append(f"<h2>The last {len(recent)} sessions</h2>" + K.table("India VIX daily", [("Day", "l"), ("Close", ""), ("Change", ""), ("Low", ""), ("High", "")],
                                                                          trs, stack=False, cls="narrow"))
        body.append('<p class="small muted">India VIX is NSE\'s measure of the volatility the NIFTY 50 index options price in over the next 30 days, '
                    'in percent a year. A higher value means option buyers are paying for larger expected moves; it is not a forecast of direction.</p>')
        items.append((f"What is India VIX today?", f"India VIX closed at {close:,.2f} on {when}" + (f", {K.pct(chg, sign=True)} on the day" if chg is not None else "") + "."))
        if pc.get("percentile") is not None:
            items.append(("Is India VIX high or low now?", f"Its close of {close:,.2f} on {when} was above {pc['percentile']:.0f}% of its daily closes in the year before, "
                          f"which ranged from {min(year):,.2f} to {max(year):,.2f}."))
        items.append(("What does India VIX measure?", "The volatility NIFTY 50 options price in for the next 30 days, as an annual percentage, worked out by NSE "
                      "from the order books of near and next-month NIFTY options."))
        summary = f"{close:,.2f}" + (f" ({K.pct(chg, sign=True)})" if chg is not None else "")
        return Page("india-vix", f"India VIX today: {when}", "India VIX today",
                    f"NSE's volatility index at the close of {e(when)}, its last {len(recent)} sessions and where it sits in its year.", body, items, when,
                    "NSE's India VIX daily open, high, low and close",
                    f"India VIX closed at {close:,.2f} on {when}" + (f" ({K.pct(chg, sign=True)})" if chg is not None else "") + ". The last 30 sessions and its 52-week range.",
                    summary)
    body.append('<p class="muted">India VIX\'s closes fill in after the next close.</p>')
    return Page("india-vix", "India VIX today", "India VIX today", "NSE's volatility index.", body,
                [("What does India VIX measure?", "The volatility NIFTY 50 options price in for the next 30 days, as an annual percentage.")], None,
                "NSE's India VIX daily open, high, low and close", "India VIX today: the latest close and the last 30 sessions.", "Not stored yet", False)


def highs() -> Page:
    from . import movers
    v = movers.cached("IN", None, None, movers.TEASER, with_live=False)
    when = K.day(v.get("as_of"))
    group = v.get("universe_name") or "NIFTY 500"
    body, items = [], []
    site = settings.PUBLIC_SITE_URL
    has = not v.get("pending")
    for k, word in (("highs", "52-week highs"), ("lows", "52-week lows")):
        lst = (v.get("lists") or {}).get(k) or {"rows": [], "total": 0}
        rs = lst["rows"][:movers.TEASER]
        if not has:
            continue
        if not rs:
            body.append(f"<h2>{word.capitalize()}</h2><p class=\"muted\">None in {e(group)} at the close of {e(when)}.</p>")
            continue
        trs = [[_company(x["s"]), (K.inr(x["px"]), x["px"] or 0), (K.change(x.get("chg")), x.get("chg") or 0),
                (K.inr(x["hi"] if k == "highs" else x["lo"]), (x["hi"] if k == "highs" else x["lo"]) or 0)] for x in rs]
        body.append(f"<h2>{word.capitalize()}</h2><p class=\"small muted\">{lst['total']:,} stocks of {e(group)} made a {word[:-1]} at the close of {e(when)}"
                    + (f"; the {len(rs)} with the largest value traded are shown." if lst["total"] > len(rs) else ".") + "</p>"
                    + K.table(f"{word} in {group}", [("Company", "l"), ("Close", ""), ("1 day", ""), ("High" if k == "highs" else "Low", "")], trs))
        items.append((f"How many stocks hit a {word[:-1]} today?", f"{lst['total']:,} stocks of {group} at the close of {when}: a "
                      + ("high above every high of the 52 weeks before." if k == "highs" else "low below every low of the 52 weeks before.")))
    if not has:
        body.append('<p class="muted">The lists fill in after the next market close.</p>')
    body.append(f'<div class="card signin" data-signin><p><b>Every stock at a 52-week high or low</b>, any index, a smallest market value and a CSV are on '
                f'StratLab\'s Basic plan.</p><a class="btn" href="{e(site)}/invest/movers?region=IN&amp;list=highs">Sign in for the full lists</a></div>')
    body.append('<p class="small">The same close\'s gainers, losers, most traded and volume spikes: <a href="/stocks/in/movers">India market movers</a>.</p>')
    tot = ((v.get("lists") or {}).get("highs") or {}).get("total") or 0
    return Page("52-week-high", f"52-week high stocks today: {when}" if when else "52-week high stocks today", "52-week highs today",
                f"The {e(group)} stocks that made a new 52-week high or low at the close of {e(when)}.", body, items, when,
                "each stock's daily close and its 52 weeks before, from StratLab's breadth run",
                f"{tot:,} {group} stocks at a 52-week high at the close of {when}, and the 52-week lows.", f"{tot:,} new highs" if has else "Not stored yet", has)


def results_week() -> Page:
    from . import results
    t = today()
    cal = results.load("IN")
    end = t + timedelta(days=AHEAD_DAYS - 1)
    rows = sorted((r for r in cal["rows"] if t.isoformat() <= r["date"] <= end.isoformat()), key=lambda r: (r["date"], r["symbol"]))
    body, items = [], []
    if rows:
        trs = []
        for r in rows:
            purpose = K.clean(r.get("purpose"))
            trs.append([_company(r["symbol"]), (K.day(r["date"]), r["date"]), e(results.WHEN.get(r.get("when") or "", "")) or "–", e(purpose[:90]) or "–"])
        body.append(f"<h2>Reporting from {e(K.day(t))} to {e(K.day(end))}</h2>"
                    + K.table("Results calendar", [("Company", "l"), ("Date", ""), ("When", ""), ("The exchange's notice", "l")], trs))
        first = rows[:8]
        items.append(("Which companies announce results this week?", ", ".join(f"{r['symbol']} ({K.day(r['date'])})" for r in first)
                      + (f", and {len(rows) - len(first)} more in the two weeks to {K.day(end)}." if len(rows) > len(first) else ".")))
    else:
        body.append(f'<p class="muted">No results dates are stored between {e(K.day(t))} and {e(K.day(end))}.</p>')
    later = sorted((r for r in cal["rows"] if r["date"] > end.isoformat()), key=lambda r: (r["date"], r["symbol"]))
    if later:          # invest236: a date announced weeks ahead is public, so it is listed, not held back until its fortnight
        body.append(f"<h2>Announced for later, to {e(K.day(later[-1]['date']))}</h2>"
                    + K.table("Results dates announced for later", [("Company", "l"), ("Date", ""), ("The exchange's notice", "l")],
                              [[_company(r["symbol"]), (K.day(r["date"]), r["date"]), e(K.clean(r.get("purpose"))[:90]) or "–"] for r in later[:results.LATER_ROWS]])
                    + (f'<p class="small muted">The next {results.LATER_ROWS} of {len(later):,}.</p>' if len(later) > results.LATER_ROWS else ""))
    body.append('<p class="small muted">Dates are as the companies announced them to the exchange (a board meeting to consider the results); a company '
                'can move its date.</p>')
    items.append(("Where do these dates come from?", "From the board meetings the companies notified to the exchange to consider their results."))
    return Page("results-calendar", f"Results calendar this week: {K.day(t)}", "Results calendar: this week and next",
                f"The Indian companies announcing their results from {e(K.day(t))} to {e(K.day(end))}, as they notified the exchange.", body, items,
                K.day(str(cal.get("at") or "")[:10]) or K.day(t.isoformat()), "the board-meeting notices the companies filed with the exchange",
                f"{len(rows)} Indian companies announce results between {K.day(t)} and {K.day(end)}: " + ", ".join(r["symbol"] for r in rows[:6]) + ".",
                f"{len(rows)} companies in the next two weeks", bool(cal.get("at")))


def ex_dividend() -> Page:
    from . import corp_actions
    t = today()
    cal = corp_actions.load_cached("IN")
    end = t + timedelta(days=AHEAD_DAYS - 1)
    rows = sorted((r for r in cal.get("rows") or [] if r.get("kind") == "dividend" and t.isoformat() <= str(r.get("ex_date") or "") <= end.isoformat()),
                  key=lambda r: (r["ex_date"], r["symbol"]))
    body, items = [], []
    if rows:
        trs = [[_company(r["symbol"]), (K.day(r["ex_date"]), r["ex_date"]), (K.day(r.get("record_date")) or "–", r.get("record_date") or ""),
                e(str(r.get("label") or "Dividend")), (K.inr(r.get("amount")), r.get("amount") or 0)] for r in rows]
        body.append(f"<h2>Going ex from {e(K.day(t))} to {e(K.day(end))}</h2>"
                    + K.table("Ex-dividend dates", [("Company", "l"), ("Ex-date", ""), ("Record date", ""), ("Type", ""), ("Amount a share", "")], trs))
        items.append(("Which stocks go ex-dividend this week?", ", ".join(f"{r['symbol']} ({K.day(r['ex_date'])}, {K.inr(r.get('amount'))})" for r in rows[:8])
                      + (f", and {len(rows) - 8} more to {K.day(end)}." if len(rows) > 8 else ".")))
    else:
        body.append(f'<p class="muted">No dividend going ex between {e(K.day(t))} and {e(K.day(end))} is stored.</p>')
    body.append('<p class="small muted">Amounts are per share as the companies announced them. India settles trades the next day, so the ex-date and the '
                'record date are the same day: shares bought on or after it don\'t get the dividend.</p>')
    items.append(("What is an ex-dividend date?", "The first day the shares trade without the right to the dividend. To get it, the shares must be "
                  "bought before the ex-date."))
    return Page("ex-dividend", f"Ex-dividend dates this week: {K.day(t)}", "Ex-dividend dates: this week and next",
                f"The Indian companies whose dividends go ex from {e(K.day(t))} to {e(K.day(end))}, with the amount and the record date.", body, items,
                K.day(str(cal.get("at") or "")[:10]) or K.day(t.isoformat()), "the exchange's corporate actions list",
                f"{len(rows)} dividends go ex between {K.day(t)} and {K.day(end)}: " + ", ".join(r["symbol"] for r in rows[:6]) + ".",
                f"{len(rows)} dividends in the next two weeks", bool(cal.get("at")))


def deals_day() -> Page:
    from . import deals
    t = today()
    day, got = None, []
    for back in range(DEALS_BACK + 1):
        d = (t - timedelta(days=back)).isoformat()
        rows = db.json_value(db.get_setting(deals.DAY_KEY + d), [])
        bb = [r for r in rows if isinstance(r, dict) and r.get("kind") in ("bulk", "block")]
        if bb:
            day, got = d, deals.tidy_items(bb)
            break
    body, items = [], []
    when = K.day(day)
    if got:
        got.sort(key=lambda r: -(sp._num(r.get("value")) or 0))
        shown = got[:DEALS_SHOWN]
        trs = [[_company(r["symbol"]), e(str(r.get("label") or "")), e(str(r.get("who") or "")), e(deals.SIDE_WORD.get(r.get("side"), str(r.get("side") or ""))),
                (K.count(r.get("qty")), r.get("qty") or 0), (K.inr(r.get("price")), r.get("price") or 0),
                (K.crore((sp._num(r.get("value")) or 0) / 1e7), r.get("value") or 0)] for r in shown]
        body.append(f"<h2>Deals filed on {e(when)}</h2><p class=\"small muted\">{len(got)} bulk and block deals"
                    + (f"; the {len(shown)} largest by value are shown" if len(got) > len(shown) else "") + ".</p>"
                    + K.table(f"Bulk and block deals on {when}", [("Company", "l"), ("Kind", ""), ("Who", "l"), ("Side", ""), ("Shares", ""), ("Price", ""), ("Value", "")], trs))
        big = shown[:3]
        items.append((f"What were the biggest bulk and block deals on {when}?", "; ".join(
            f"{r.get('who')} {deals.SIDE_WORD.get(r.get('side'), r.get('side'))} {K.count(r.get('qty'))} shares of {r['symbol']} ({K.crore((sp._num(r.get('value')) or 0) / 1e7)})"
            for r in big) + "."))
    else:
        body.append('<p class="muted">No bulk or block deals are stored for the last week.</p>')
    items.append(("What is a bulk deal and a block deal?", "A bulk deal is a trade in a stock of more than 0.5% of its shares in a day, reported by the "
                  "broker; a block deal is a single trade of at least ₹10 crore done in the exchange's separate block-deal window."))
    body.append('<p class="small muted">As the exchange published them. A deal is one party\'s trade on one day; it says nothing about the company.</p>')
    return Page("bulk-block-deals", f"Bulk and block deals today: {when}" if when else "Bulk and block deals today", "Bulk and block deals today",
                f"The bulk and block deals the exchange published for {e(when) if when else 'the latest session'}: who bought or sold, how many shares, at what price.",
                body, items, when, "the exchange's bulk and block deal lists",
                (f"{len(got)} bulk and block deals on {when}, largest first: who bought or sold, shares, price and value." if got else
                 "Bulk and block deals on NSE and BSE, as the exchange publishes them."), f"{len(got)} deals on {when}" if got else "None stored", bool(got))


BUILDERS = {"fo-ban-list": fo_ban, "fii-dii": fii_dii, "india-vix": india_vix, "52-week-high": highs, "results-calendar": results_week,
            "ex-dividend": ex_dividend, "bulk-block-deals": deals_day}


def _safe(slug: str) -> Page | None:
    try:
        return BUILDERS[slug]()
    except Exception as ex:
        print("daily pages: page not built:", slug, type(ex).__name__, str(ex)[:160])
        return None


def draw(p: Page) -> str:
    site = settings.PUBLIC_SITE_URL
    crumbs, trail = K.crumbs([("Market data", path("market-data")), (p.h1, path(p.slug))])
    name = NAMES[p.slug]
    qa, ld = K.faq(p.items, f"Questions about the {name if name.split()[0] in ('F&O', 'FII', 'India') else name[0].lower() + name[1:]}")
    others = [(path(s), NAMES[s]) for s in PAGES[1:] if s != p.slug] + [("/ipo/in", "IPOs"), ("/stocks/in/movers", "Market movers")]
    as_of = f'<p class="small muted" data-as-of>As of {e(p.as_of)}.</p>' if p.as_of else ""
    body = [crumbs, f"<h1>{e(p.h1)}</h1>", as_of, f'<p class="lede">{p.lede}</p>', *p.body, qa, K.source(p.source, p.as_of),
            "<h2>More market data</h2>" + K.links(others, "More market data")]
    return K.page(p.title, p.desc, site + path(p.slug), "".join(body), ld=[trail, *ld], robots="index,follow" if p.has_data else "noindex,follow", src="market")


def hub() -> str:
    site = settings.PUBLIC_SITE_URL
    crumbs, trail = K.crumbs([("Market data", path("market-data"))])
    rows = []
    for s in PAGES[1:]:
        p = _safe(s)
        rows.append([(f'<a href="{e(path(s))}">{e(NAMES[s])}</a>', NAMES[s].lower()), e(p.summary if p else "–"), (e(p.as_of or "–") if p else "–")])
    try:
        from . import ipo as I
        now = datetime.now(timezone.utc)
        live = I.load("IN")
        n_open = sum(1 for r in live["rows"] if I.stage_of(r, now) == "open")
        n_up = sum(1 for r in live["rows"] if I.stage_of(r, now) == "upcoming")
        rows.append([('<a href="/ipo/in">IPOs</a>', "ipos"), f"{n_open} open, {n_up} upcoming", K.day(str(live.get("as_of") or "")[:10]) or "–"])
    except Exception as ex:
        print("daily pages: IPO count not read:", str(ex)[:120])
    rows.append([('<a href="/stocks/in/movers">Market movers</a>', "market movers"), "Gainers, losers, most traded", "–"])
    t = today()
    body = [crumbs, "<h1>Indian market data today</h1>", f'<p class="lede">The day\'s lists for India\'s stock market in one place, each from the exchange\'s '
            f"own files, as of {e(K.day_long(t.isoformat()))}.</p>",
            K.table("Indian market data today", [("Page", "l"), ("Today", "l"), ("As of", "")], rows, sort=False),
            K.source("the exchanges' published lists and files, as StratLab's jobs store them", K.day(t.isoformat()))]
    return K.page("Indian market data today: F&O ban, FII DII, India VIX and more", "The day's F&O ban list, FII and DII flows, India VIX, 52-week highs, "
                  "results calendar, ex-dividend dates and bulk deals for India's stock market, each with its date.", site + path("market-data"), "".join(body),
                  ld=[trail], src="market")


def _serve(slug: str):
    if slug == "market-data":
        page = K.kept("daily:hub", TTL, hub)
    else:
        def build():
            p = _safe(slug)
            return draw(p) if p else None
        page = K.kept(f"daily:{slug}", TTL, build)
    if page is None:
        return HTMLResponse(K.missing("Not available right now", "This page's data couldn't be read just now. Try again in a few minutes.",
                                      [(path("market-data"), "Market data today")]), status_code=503, headers={"Retry-After": "120", "Cache-Control": "no-store"})
    return HTMLResponse(page, headers=K.headers(TTL))


def _route(slug: str):
    def handler():
        return _serve(slug)
    handler.__name__ = "daily_" + slug.replace("-", "_")
    handler.__doc__ = f"The public {NAMES.get(slug, 'market data')} page for India (seo208), from stored data."
    return handler


for _s in PAGES:
    router.add_api_route(path(_s), _route(_s), methods=["GET"], response_class=HTMLResponse, include_in_schema=False)


@router.get("/market", include_in_schema=False)
@router.get("/market/", include_in_schema=False)
@router.get("/market/in/", include_in_schema=False)
@router.get("/market/IN", include_in_schema=False)
def market_root():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/market/in", status_code=301)


def sitemap_rows(site: str) -> list[tuple[str, str | None]]:
    """The daily pages with something stored (one with nothing yet is noindex, so not listed), each with the day of its data; the hub with
    the newest of them."""
    out = []
    for s in PAGES[1:]:
        p = _safe(s)
        if p and p.has_data:
            out.append((site + path(s), p.day()))
    newest = max((d for _, d in out if d), default=None)
    return [(site + path("market-data"), newest or today().isoformat())] + out
