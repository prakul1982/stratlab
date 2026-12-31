"""F: the company deck's closing pages (company plan section 4): 22 method and sources, and the appendix (the statements year by year on
the company's basis, standalone beside consolidated, the quarters and the full peer table)."""
from __future__ import annotations

import re

from .... import half_years
from ....data_rules import NOT_FOUND_IN, OTHER_INCOME
from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import refs as R
from . import statements
from .base import DISCLAIMER, ai_use, Ctx, cell, quoted, sec_industry, section, stated, text, top_line, usable, year_table

GAP_WORDS = {"not_disclosed": NOT_FOUND_IN, "not_read_yet": "not read yet", "not_filed_in_market": "not filed in this market",
             "source_unavailable": "its source could not be read", "too_few_peers": ""}          # ov r1 (Ulta, of nine peers: "Left out ...: Banco Santander: too few peers to compare"): each such gap says it in its own words
SECTION_WORDS = {"cover": "Cover", "findings": "What the filings show", "business": "The business and how it earns",
                 "financials": "Sales and profit over the years", "margins": "Margins and returns", "cash": "Profit into cash",
                 "working_capital": "Working capital", "balance": "Balance sheet", "quarters": "The quarters", "peers": "Peers and valuation",
                 "ownership": "Who owns it", "events": "Filings and events", "segments": "Segments", "stakes": "What it owns in listed companies", "lens": "The industry's own measures",
                 "valuation": "Valuation over time", "management": "Management: said and done", "trades": "Who is buying and selling",
                 "risks": "What moves the stock", "flags": "What most investors miss", "assumes": "What the price assumes",
                 "lenders_quality": "Asset quality", "lenders_funding": "Funding and growth", "lenders_capital": "Capital and returns",
                 "insurers_solvency": "Solvency and claims", "insurers_persistency": "Persistency and new business",
                 "returned": "Cash returned to shareholders", "seasons": "The seasons", "positives": "Overlooked positives"}
# cdeck2b: phase 2 draws segments, the multiple over the years, management, trades and what moves the stock (each named above when it has
# nothing to show); the checks of the filings that most investors miss come in a later release (plan section 11, phase 3)
LATER = [("flags", "Not drawn: the checks of its filings are not part of this deck yet")]


def method(ctx: Ctx):
    m = ctx.model
    # cfix191: each step's words held to three lines, so the definitions table fits beside the diagram on this page for every company
    # (four lines left a long-worded company's table, by a few hundredths of an inch, in the appendix and this page half empty: W6)
    parts = [{"name": text("Stored filings"), "what": text(f"The statements, quarters{'' if m.header.region == 'US' else ', shareholding'} and filings as filed "
                                                         f"with {R.filed_with(m.header.region)}, and the closing prices."), "products": []},
             {"name": text("One company model"), "what": text("Every figure read once with its source and period; every ratio and growth "
                                                            "rate worked out once."), "products": []},
             {"name": text("Checks"), "what": text("Figures reproduce their source; every printed number names its figure; facts, not "
                                                  "advice."), "products": []},
             {"name": text("This deck"), "what": text("Each page leads with one picture of one measure, with its source line."),
              "products": []}]
    blocks = [S.visual("nodes", "how_made", "How this deck is made", {"parts": parts},
                       "From the stored filings to this deck: nothing is read live and no figure is written by AI.", min_h=1.6)]
    rows = []
    h = m.header
    note = h.basis_note if h.basis_note and not _digits(h.basis_note) else ""
    whole = note.endswith(".")          # sentences of its own: after the unit, never "...count in it., in $ million"
    rows.append(S.row("basis", {"what": text("Basis"), "text": text(f"{h.basis.capitalize()} statements" + (f": {note}" if note and not whole else "")
                                                                   + ", in " + R.amount_unit(m) + "." + (f" {note}" if whole else ""))}))
    if ctx.holding:
        rows.append(S.row("family", {"what": text("Family"), "text": text("The exchange files it as a holding company: it is read on its book value and the "
                                                                          "return on it, as a financial company is, and on what it owns.")}))
    elif ctx.family:
        ev = next((e for e in h.family_evidence if e.text and not _digits(e.text)), None)
        from .lens import family_word, in_family
        rows.append(S.row("family", {"what": text("Family"), "text": text(f"Read as a company of the {in_family(family_word(ctx.family, h.region))} family"
                                                                          + (f", from {_evidence(ev.kind)}{_said(ev.text)}" if ev else "") + ".")}))
    if m.peers.basis:
        rows.append(S.row("peers", {"what": text("Peers"), "text": text(_peer_words(m.peers.basis, h.region) + (
            # ov r1 (Hindustan Petroleum: "a family median of 31.6%" and "a peer median of 18.8%" of one measure, a page apart): the two groups
            " A family median is of those among them whose business is of its own kind; three with the figure make one."
            if _family_median(ctx) else ""))}))
    rows.append(S.row("reading", {"what": text("Reading the figures"), "text": text(
        "Growth is compound a year between the years named, worked out, as ratios are, before amounts are rounded. Years and quarters carry "
        "the month they end in. Marks: n.m. not meaningful (a base that is tiny or a loss, a profit above the sales, or a loss of more than twice the sales), n.a. not applicable, – not stored (never a zero), few: too few for "
        "a median." + later_words(*later_bases(m)))}))
    rows.append(S.row("ai", {"what": text("AI"), "text": text(ai_use(ctx.model, ctx.audience))}))
    ar_row = annual_row(ctx)
    if ar_row is not None:
        rows.append(ar_row)
    rows.append(S.row("disclaimer", {"what": text("Please note"), "text": text(DISCLAIMER)}))
    blocks.append(S.table("definitions", "Definitions and sources", [S.col("what", "Term"), S.col("text", "What it means here")], rows, priority=2))
    # cdeck2b: one row a page: a page left out says why, with the model's own gaps for it after; a page drawn with a part missing says
    # that part
    details: dict[str, list[str]] = {}
    seen, unread = set(), set()
    small: dict[str, str] = {}          # ov r1 ("...is classified for the company; The next results date"): a line that follows a semicolon starts as it was written
    for g in m.data_gaps:
        what = _plain(g.what)
        name = page_name(ctx, g.section)
        if what.lower().startswith(name.lower() + ": "):            # ov252: the row is named after its page, which its words don't say again
            what = what[len(name) + 2:]
        if (g.section, g.what) in seen or not what or g.section in OWN_TABLES:
            continue
        seen.add((g.section, g.what))
        why = GAP_WORDS.get(g.why, g.why)
        line = _cut(f"{what[:1].upper()}{what[1:]}" + ("" if why.lower() in what.lower() or why == GAP_WORDS["not_read_yet"] and (what.endswith((" is not stated", " is not stored")) or " period stored" in what or ": not stored yet" in what) else f": {why}"), GAP_CHARS)
        details.setdefault(g.section, []).append(line)
        small[line] = f"{what[:1]}{line[1:]}"
        if g.why in ("not_read_yet", "source_unavailable"):
            unread.add(line)
    gaps = []
    done = set()
    same: dict[str, int] = {}       # cfix191: pages left out for the same reason and nothing more share one row, the reason said once
    for o in ctx.omitted:
        if o["id"] in done or _digits(o["why"]):
            continue
        done.add(o["id"])
        # ov252 (HUDCO: "Not drawn: fewer than two quarters are stored; No stored quarters: its source could not be read"): a page left out has said that
        # nothing is stored; only what else the model says of it follows
        more = [w for w in details.pop(o["id"], []) if w not in unread][:GAP_DETAILS]
        where = top_line(ctx, page_name(ctx, o["id"]))     # deep206deck: a lender's revenue
        if not more and o["why"] in same:
            r = gaps[same[o["why"]]]
            r["key"] += f"+{o['id']}"
            r["cells"]["where"] = text(f"{r['cells']['where']['text']}; {where}")
            continue
        if not more:
            same[o["why"]] = len(gaps)
        gaps.append(S.row(f"left:{o['id']}", {"where": text(where), "what": text("; ".join([f"Not drawn: {o['why']}"] + [small.get(x, x) for x in more]) + ".")}))
    for sec, lines in details.items():
        for k in range(0, len(lines), GAP_DETAILS):
            gaps.append(S.row(f"gap:{sec}:{k}", {"where": text(top_line(ctx, page_name(ctx, sec))),
                                                 "what": text("; ".join(x if not i else small.get(x, x) for i, x in enumerate(lines[k:k + GAP_DETAILS])) + ".")}))
    gaps += annual_gaps(ctx)
    for i, what in enumerate(ctx.unread):          # one click (plan 6.3): a read started with this deck that has not landed yet
        if not _digits(what):
            gaps.append(S.row(f"unread:{i}", {"where": text("Reads"), "what": text(f"Not read yet: {what}; the next deck has it.")}))
    from .flags import allowed as flags_allowed
    for sid, words in LATER:
        if sid == "flags" and flags_allowed(ctx.audience):      # cdeck3b: drawn for this reader (page 19), so not "a later release"
            continue
        gaps.append(S.row(f"later:{sid}", {"where": text(SECTION_WORDS[sid]), "what": text(words + ".")}))
    blocks.append(S.table("gaps", "What this deck does not show, and why", [S.col("where", "Page"), S.col("what", "Why")], gaps,
                          "A page with no figure to show is left out and named here, never drawn empty.", priority=3))
    return section("method", "method", "Method and sources", H.method(m, ctx.sym), blocks)


# cdeck5b (phase 5): the annual report the checks of page 19 read, named with its date, and what of it was not read
ANNUAL_READ = {"auditor": "the auditor's report and its CARO annexure", "contingent": "the note on contingent liabilities",
               "capex": "the notes on capital work in progress by age and on borrowing costs", "concentration": "the segment note"}


def page_name(ctx: Ctx, sid: str) -> str:
    """A page's name on the method page; R211: a US insurer's own pages by their US names (docs/sections/lenders.page_words)."""
    from .lenders import US_PAGES, page_words
    return page_words(ctx, sid)[0] if sid in US_PAGES else SECTION_WORDS.get(sid, sid.replace("_", " ").capitalize())


def _month(d: str) -> str:
    from datetime import date
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%b %Y")
    except ValueError:
        return ""


def annual_row(ctx: Ctx):
    """The method page's row naming the annual report the checks rest on (only where this reader's deck prints one of them)."""
    from .base import annual_printed
    m = ctx.model
    if not annual_printed(m, ctx.audience):
        return None
    ar = m.annual_report
    read = [ANNUAL_READ[s.section] for s in ar.sections if s.state == "read" and s.section in ANNUAL_READ]
    what = (", ".join(read[:-1]) + (" and " if len(read) > 1 else "") + read[-1]) if read else "its notes"
    filed = _month(ar.filed_at)
    return S.row("annual_report", {"what": text("Annual report"), "text": [
        text(f"The annual report for the year to {ar.year_label} ("), quoted(ar.title or "Annual report", "filing"),
        text(f"), filed with the exchange in {filed}. AI read {what}; each fact the checks print names its page in the report, and a fact is kept only "
             "when its quote stands on that page word for word and its figure is in the quote.")]})


def annual_gaps(ctx: Ctx) -> list:
    """The parts of the annual report the checks could not read, each with why (never guessed)."""
    from .base import annual_printed
    m = ctx.model
    if getattr(m, "annual_report", None) is None or not annual_printed(m, ctx.audience):
        return []
    out = []
    for s_ in m.annual_report.sections:
        if s_.state == "read" or s_.section not in ANNUAL_READ or _digits(s_.why):
            continue
        what = ANNUAL_READ[s_.section]
        why = "not found in the report" if s_.state == "not_found" else _plain(s_.why) or "not read yet"
        out.append(S.row(f"annual:{s_.section}", {"where": text(SECTION_WORDS["flags"]),
                                                   "what": text(f"From the annual report, {what}: {why}.")}))
    return out


OWN_TABLES = frozenset({"lens"})   # pages whose every gap is in their own table already (the industry's measures, each with why)
GAP_DETAILS = 2                  # the model's gaps said in one row of the page they belong to (more go to their own rows)
GAP_CHARS = 140


def _cut(t: str, n: int) -> str:
    from ....theme_engine.narrative.text import whole_clause
    t = " ".join(str(t or "").split()).rstrip(".")
    return t if len(t) <= n else whole_clause(t, n).rstrip(".,;:")


PLAIN_WORDS = {"targets": "goals", "target": "goal"}      # the gaps' words said without the advice line's banned words (S1)


def _plain(t: str) -> str:
    """A model's gap in words this page may print: its words with no figure (C1) and none of the banned words (S1), else ""."""
    import re

    from ...gates.advice import banned_in
    # ov r1: how the store keeps a thing is no reader's reason: "(stored filings read before pledges were parsed)", "(kept with the long piece when the
    # standalone page is read)", "(not in this build's inputs)", ": kept with the long piece; the promoter share is ..."
    t = re.sub(r" \([^()]*(?:\bparsed|\blong piece\b|\bbuild's inputs\b|\blens file\b|\(?K\d+)[^()]*\)", "", " ".join(str(t or "").split()))
    t = re.sub(r": kept with the long piece(?:; )?", lambda m: ": " if m[0].endswith("; ") else "", t).replace(" held in the server's price cache", " stored")
    if t.startswith("segment shares of revenue: named, not stated"):          # (Voltas: said a second time after "states no share of revenue for them")
        return ""
    for w, x in PLAIN_WORDS.items():
        t = re.sub(rf"\b{w}\b", x, t)
    return "" if not t or _digits(t) or banned_in(t) else t


def _digits(t: str) -> bool:
    return any(ch.isdigit() for ch in str(t or ""))


def _evidence(kind: str) -> str:
    return {"theme_layer": "the theme it is counted in", "industry": "its filed industry", "words": "its own description"}.get(kind, kind)


_LAYER = re.compile(r"theme '(.+?)', layer '(.*?)'(?: \(.*\))?$")


def _said(text: str) -> str:
    """The evidence in a reader's words (ov252: a deck printed "theme 'Insurance', layer 'Life insurance underwriters' (name says 'insur', theme says
    'Insur')" and a file's name): the words that matched stay with the model, for Admin."""
    if m := _LAYER.search(text):
        return f" (“{m[1]}”, its part “{m[2]}”)" if m[2] else f" (“{m[1]}”)"          # counted in the theme, its part not stored
    text = re.sub(r" \([\w.]+\.json\)$", "", text)
    # ov r1 (“Commercial Banks, Nec”): the SEC's title as a reader knows it (stock_pages.plain_industry), without its "not elsewhere classified"
    text = re.sub(r"'([^']+)'", lambda q: f"“{sec_industry(q[1]) if text.startswith('the SEC files') else q[1]}”", text)
    if text.startswith("industry “"):
        return f", {text[9:]}"
    lead = "its own description says "
    return f", which says {text[len(lead):]}" if text.startswith(lead) else f": {text}"


MULTIPLE_APART = 0.1      # a later profit or equity this share away from the year's makes the multiple another than the one the printed figures give


def _last(m, line: str):
    v = (m.statements.lines.get(line) or [None])[-1]
    return v if v is not None and v.usable() and v.value > 0 else None


def later_bases(m) -> tuple[bool, bool]:
    """ov r1 (Alector: a P/B of 15.6x beside a market value of $481 m and a year-end equity of $79 m, 6.1 times apart; Renasant: a P/E of 9.1x beside
    $3.0 bn and a year's profit of $181 m, 16.6 times apart): whether today's P/E, and its P/B, stand on a figure later than the last full year's, and one
    far enough from it that the reader's own division gives another multiple."""
    v, n, cap = m.valuation, m.newest, m.valuation.cap
    if not m.statements.years:
        return False, False
    profit, worth = _last(m, "profit_owners") or _last(m, "profit"), _last(m, "net_worth")
    pe = bool(v.pe is not None and v.pe.usable() and v.pe_on == "ttm" and cap is not None and cap.usable() and profit
              and (cap.unit, cap.currency) == (profit.unit, profit.currency) and abs(cap.value / profit.value / v.pe.value - 1) > MULTIPLE_APART)
    pb = bool(v.pb is not None and v.pb.usable() and n.at and n.at != m.statements.years[-1].label and (n.equity or 0) > 0 and worth
              and abs(n.equity / worth.value - 1) > MULTIPLE_APART)
    return pe, pb


def later_words(pe: bool, pb: bool, whose: str = "the full year's") -> str:
    on = ["P/E stands on the last twelve months' earnings"] * pe + [f"P/B {'' if pe else 'stands '}on the newest balance sheet filed"] * pb
    return f" {' and '.join(on)}, later than {whose}." if on else ""


def _family_median(ctx: Ctx) -> bool:
    """Whether one of the industry's measures prints beside its family's median."""
    from .lens import measures
    return not any(o.get("id") == "lens" for o in ctx.omitted) and any(m["median"] for m in measures(ctx))


def _peer_words(basis: str, region: str = "IN") -> str:
    kind, _, what = basis.partition(":")
    what = sec_industry(what) if region == "US" and kind == "industry" else what
    if kind == "industry" and what and not _digits(what):
        return f"Companies of the same industry ({what}), the company itself left out of every median; three peers with a figure make a median."
    if kind == "near":
        from .market import NEAR_WORDS
        return NEAR_WORDS.get(what, NEAR_WORDS["industry"]) + " The company itself is left out of every median; three peers with a figure make one."
    if kind == "theme":
        return "Companies counted in the same part of its theme, the company itself left out of every median; three make one."
    return "Companies of the same industry, the company itself left out of every median; three peers with a figure make a median."


PL = [("Sales", "st:sales"), ("Operating costs", "st:expenses"), ("EBITDA", "st:ebitda"), ("EBITDA margin", "rs:ebitda_margin"),
      (OTHER_INCOME, "st:other_income"), ("Interest", "st:interest"), ("Depreciation", "st:dep"), ("Operating income", "st:operating_income"),
      ("Operating margin", "rs:operating_margin"), ("Profit before tax", "st:pbt"),
      ("Tax rate", "rs:effective_tax"), ("Net profit", "st:profit"), ("Net profit to shareholders", "st:profit_owners"), ("Net margin", "rs:net_margin"), ("Earnings a share", "st:eps"),
      ("Dividend payout", "st:dividend_payout")]
BS = [("Equity capital", "st:equity_capital"), ("Reserves", "st:reserves"), ("Net worth", "st:net_worth"), ("Borrowings", "st:borrowings"),
      ("Other liabilities", "st:other_liabilities"), ("Fixed assets", "st:fixed_assets"), ("Capital work in progress", "st:cwip"),
      ("Investments", "st:investments"), ("Other assets", "st:other_assets"), ("Cash", "st:cash")]
CF = [("Cash from operations", "st:cfo"), ("Cash from investing", "st:cfi"), ("Cash from financing", "st:cff"), ("Capex", "st:capex"),
      ("Free cash flow", "st:fcf"), ("Receivable days", "st:receivable_days"), ("Inventory days", "st:inventory_days"),
      ("Payable days", "st:payable_days"), ("Cash conversion cycle", "st:ccc"), ("ROCE", "st:roce"), ("ROE", "rs:roe"),
      # (the tax rate once, with the lines it belongs to: ov r1, Easy Trip Planners' "−8%" on a loss, and 28% twice on one page for the others)
      # cdeck2b: the ratios worked out once (model/ratios.py), year by year beside the lines they come from
      ("Cash from operations to net profit", "rs:cfo_to_profit"), ("Debt to equity", "rs:debt_equity"), ("Interest cover", "rs:interest_cover"),
      ("Other income, share of profit before tax", "rs:other_income_share_of_pbt")]
LENDER_OUT = {"st:ebitda", "rs:ebitda_margin", "st:operating_income", "rs:operating_margin", "st:receivable_days", "st:inventory_days", "st:payable_days", "st:ccc", "st:roce", "rs:debt_equity",
              "rs:interest_cover", "rs:cfo_to_profit", "rs:other_income_share_of_pbt"}
CHUNK = 5
WHOLE = 6                       # ov r1 (six years stored: five in one table and the latest alone on the next page): as many years stand in one table


def spans_of_years(years: list[str]) -> list[list[str]]:
    """The years of the statements' tables: all in one up to WHOLE of them, else two even halves, the older first."""
    if len(years) <= WHOLE:
        return [years] if years else []
    half = max(len(years) - CHUNK, (len(years) + 1) // 2)
    return [years[:half], years[half:]]
QUARTER_COLS = 12


def lender_line(ctx: Ctx, label: str) -> str:
    """deep206deck (a bank's appendix said "Sales" and "Interest"): a lender's or an insurer's account line as its own pages name it
    (opening._steps: "Revenue", "Interest paid"); anyone else's as it is."""
    if not (ctx.lender or ctx.insurer):
        return label
    return {"Interest": "Interest paid"}.get(label, top_line(ctx, label))


def appendix(ctx: Ctx):
    m = ctx.model
    years = ctx.years[-10:]
    # sweep198: a company with no stored year has no statement table (it is named on the method page), never a crash on an empty span
    chunks = spans_of_years(years)
    blocks = []
    basis = m.header.basis
    # cdeck2b: the three statements in one table a span of years, a band row naming each (one table taller than a page flows into the room
    # the appendix's other tables leave and splits into even parts; three tables of their own left the appendix's last page near empty)
    for k, ch in enumerate(chunks):
        span = f"{ch[0]} to {ch[-1]}" if len(ch) > 1 else ch[0]
        rows = []
        for what, rows_def, bid in (("Profit and loss", PL, "pl"), ("Balance sheet", BS, "bs"), ("Cash flow and ratios", CF, "cf")):
            # deep206deck: a lender's or an insurer's lines in its own words (its revenue and the interest it pays, never "sales")
            rd = [(lender_line(ctx, lab), p) for lab, p in rows_def if not ((ctx.lender or ctx.insurer) and p in LENDER_OUT)]
            t = year_table(ctx, f"app:{bid}:{k}", what, ch, rd)
            if t is not None:
                if rows:                # the profit and loss account leads unnamed (the table's title says so); the others are named
                    rows.append(S.row(f"band:{bid}", {"line": text(what)}, band=True))
                rows += t.rows
        if rows:
            cols = [S.col("line", "Line")] + [S.col(f"y{i}", y, True) for i, y in enumerate(ch)]
            blocks.append(S.table(f"app:statements:{k}", f"The profit and loss account, balance sheet and cash flow, {basis}, {span}", cols, rows,
                                  "As filed, a column a year; – where a line is not stored.", priority=3, appendix=True))
    sa = [(top_line(ctx, lab), p) for lab, p in (("Sales, standalone", "sa:sales"), ("Sales, consolidated", "st:sales"), ("Net profit, standalone", "sa:profit"),
                                  ("Net profit, consolidated", "st:profit"), ("Net worth, standalone", "sa:net_worth"),
                                  ("Borrowings, standalone", "sa:borrowings"))]
    if any(usable(ctx, f"sa:{x}@{y}") for x in ("sales", "profit") for y in years):
        t = year_table(ctx, "app:standalone", "Standalone beside consolidated", years[-5:], sa, "The standalone company alone, beside the "
                       "group as consolidated.", appendix=True, priority=3)
        if t is not None:
            blocks.append(t)
    rest = []
    for i, r in enumerate(m.statements.restated):
        if usable(ctx, f"restated:{i}:now"):
            rest.append(S.row(f"r{i}", {"year": text(r.year), "line": text(r.line.replace("_", " ")), "before": cell(ctx, f"restated:{i}:before"),
                                        "now": cell(ctx, f"restated:{i}:now")}))
    if rest:
        blocks.append(S.table("app:restated", "Years the company restated", [S.col("year", "Year"), S.col("line", "Line"),
                              S.col("before", "As first filed", True), S.col("now", "As restated", True)], rest, appendix=True, priority=3))
    qs = [q for q in ctx.quarters if usable(ctx, f"q:sales@{q}") or usable(ctx, f"q:profit@{q}")][-13:]
    if qs:
        # cdeck2b: a row a line, a column a quarter (seven rows: the table sits beside another on an appendix page, never alone)
        what = "Revenue" if ctx.lender or ctx.insurer else "Sales"
        qs = qs[-QUARTER_COLS:]
        lines = [(what, "sales"), ("Net profit", "profit"), ("EBITDA margin", "opm"), ("Operating margin", "operating_margin"), (OTHER_INCOME, "other_income"),
                 ("Earnings a share", "eps"), (f"{what} on a year before", "sales_yoy"), ("Profit on a year before", "profit_yoy")]
        rows = [S.row(f, {"line": text(lab), **{f"q{i}": stated(ctx, f"q:{f}@{q}")
                                                for i, q in enumerate(qs)}})
                for lab, f in lines if any(usable(ctx, f"q:{f}@{q}") for q in qs)]
        blocks.append(S.table("app:quarters", f"Every {half_years.word(m.quarterly.months)} stored", [S.col("line", "Line")] + [S.col(f"q{i}", q, True) for i, q in enumerate(qs)],
                              rows, statements.whose(ctx), appendix=True, priority=3))
    if not blocks:
        return None
    head = H.first(m, ["The statements behind this deck: ", H.Count("model:years", " year", " years"), ", on the ", basis, " basis"])
    return section("appendix", "appendix", "Appendix", head, blocks)
