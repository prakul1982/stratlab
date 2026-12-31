"""More of what an Indian offer document gives, read by fixed rules (Release 241, picture 71): the split of the offer, what the promoters
and sellers paid, the balance sheet and cash flows, the contingent liabilities, the court cases, the managers and registrar, and the
document's own sentences on its order book, customers, staff, capacity, dividends and any pre-IPO placement.

ipo_docs.py finds the pages and their tables; this file only reads more from the same pages, so nothing is downloaded or asked twice.
Every fact carries the page of the PDF it is on. A table the rules can't read exactly as printed is left out, never guessed: the page
then says to open the document. Amounts are in crore."""
from __future__ import annotations

import re

from . import ipo_docs as D

BLANK = re.compile(r"\[\s*[●•]\s*\]")
SHARES = re.compile(r"(?<!\d)(?<!\d,)(\d[\d,]{3,20})\s*(?:\*|#|\^|\(\d\))*\s*(?:fully paid[- ]up\s+)?equity shares?\b", re.I)
RUPEES = re.compile(r"aggregating\s+(?:up\s*to\s+|to\s+)?(?:₹|Rs\.?)\s*([\d,]+(?:\.\d+)?)\s*(million|mn|lakhs?|crores?)", re.I)


def flat(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def num(tok: str) -> float | None:
    t = (tok or "").strip().rstrip("*#^@")
    if t.lower() in ("nil", "-", "–"):
        return 0.0
    try:
        return float(t.replace(",", ""))
    except ValueError:
        return None


# ---------- the offer: how it is split ----------
# in the order the table prints them; a line's text runs to the next line the list knows
OFFER_LINES = (
    ("total", r"^[^\S\n]{0,60}(?:The\s+)?(?:Offer|Issue) of (?:up\s*to )?Equity Shares|^[^\S\n]{0,60}Equity Shares Offered", "The whole offer"),
    ("fresh", r"^[^\S\n]{0,60}(?:of which:?\s*)?(?:\(?[ivx]+\)\s*)?Fresh Issue\b", "New shares the company sells"),
    ("ofs", r"^[^\S\n]{0,60}(?:\(?[ivx]+\)\s*)?Offer for Sale\b", "Shares the present owners sell"),
    ("maker", r"^[^\S\n]{0,60}(?:(?:Issue|Offer|Equity Shares)\s+)?(?:Reserved for (?:the )?Market Makers?|Market Maker (?:Reservation )?Portion)", "Kept for the market maker"),
    ("staff", r"^[^\S\n]{0,60}(?:\(?[a-zivx]+\)\s*)?Employee Reservation Portion", "Kept for employees"),
    ("owners", r"^[^\S\n]{0,60}(?:\(?[a-zivx]+\)\s*)?\w*\s*Shareholders? Reservation Portion", "Kept for the parent's shareholders"),
    ("net", r"^[^\S\n]{0,60}(?:The\s+)?Net (?:Issue|Offer)\b", "Open to the public"),
    ("qib", r"^[^\S\n]{0,60}(?:\(?[A-C][).]?\)?\s*)?(?:QIB (?:Portion|Category)|Qualified Institutional Buyers?)", "Large institutions (QIB)"),
    ("anchor", r"^[^\S\n]{0,60}(?:\(?[a-z]+\)\s*)?Anchor Investor Portion", "Of these, for anchor investors"),
    ("nii", r"^[^\S\n]{0,60}(?:\(?[A-C][).]?\)?\s*)?Non\s*[-–]?\s*Institutional (?:Portion|Category|Investors?|Bidders?)", "High bids (non-institutional)"),
    ("retail", r"^[^\S\n]{0,60}(?:\(?[A-D][).]?\)?\s*)?(?:Retail (?:Individual )?(?:Portion|Category|Investors?|Bidders?)|Individual Investors? (?:Portion|Category))", "Small bids (retail)"),
    ("before", r"^[^\S\n]{0,60}Equity Shares outstanding (?:as at the date of this[^\n]*\s)?(?:prior to|before|pre)", "Shares before the offer"),
    ("after", r"^[^\S\n]{0,60}Equity Shares outstanding (?:after|post)", "Shares after the offer"),
    ("end", r"^[^\S\n]{0,60}(?:Use of|Objects of the|Utili[sz]ation of)\b", ""),
)


CATS = {"qib": r"Qualified Institutional|\bQIBs?\b", "nii": r"Non[- ]?\s*Institutional", "retail": r"Retail Individual|\bRIBs?\b|Individual Investors?|Individual Bidders?"}
CATEGORY = re.compile(r"\bnot (more|less) than (\d{1,2}(?:\.\d+)?)\s*% of the (?:Net )?(?:Offer|Issue)\b(.{0,140})", re.I)


def _category(pages: list[str], key: str) -> dict | None:
    """The share of the offer the document keeps for one kind of bidder ("not less than 35% of the Offer ... Retail Individual
    Bidders"): {"pct", "least"}. Read from the first page that says it."""
    for pg in pages:
        if "%" not in pg:
            continue
        for m in CATEGORY.finditer(flat(pg)):
            who = re.split(r"[,;]|\bnot (?:more|less) than\b|\. ", m.group(3), flags=re.I)[0]
            hits = [(h.start(), k) for k, pat in CATS.items() if (h := re.search(pat, who, re.I))]
            if hits and min(hits)[1] == key:
                return {"pct": float(m.group(2)), "least": m.group(1).lower() == "less"}
    return None


def offer_split(pages: list[str]) -> dict | None:
    """"The Offer" table of the introduction: {"page", "rows": [{key, label, shares, amount}], "before", "after"}. A line whose figures
    the document leaves as [●] until the price is set is left out."""
    for i, pg in enumerate(pages):
        if not re.search(r"^[^\S\n]{0,60}(?:SECTION [IVX]+\s*[–:-]\s*)?THE (?:ISSUE|OFFER)\s*$", pg, re.M) or not re.search(r"summari[sz]es?|sets? (?:forth|out) (?:the )?details", pg, re.I):
            continue
        text = pg + ("\n" + pages[i + 1] if i + 1 < len(pages) and not re.search(r"outstanding (?:after|post)", pg, re.I) else "")
        marks = []
        for key, pat, label in OFFER_LINES:
            m = re.search(pat, text, re.M | re.I)
            if m:
                marks.append((m.start(), m.end(), key, label))
        marks.sort()
        rows, got = [], {}
        for k, (_, end, key, label) in enumerate(marks):
            if key == "end":
                break
            stop = marks[k + 1][0] if k + 1 < len(marks) else end + 400
            # a part's own lines ("of which: ...") are not the part: the first figure must come before them
            body = re.split(r"\bof which\b|\bconsist(?:s|ing) of\b|\bcomprises\b|\n[^\S\n]{0,60}Pre[- ]and", text[end:stop], maxsplit=1, flags=re.I)[0]
            body = re.split(r"\b(?:One|Two)[- ]third", body, maxsplit=1)[0]
            sh, rs = SHARES.search(body), RUPEES.search(body)
            blank = BLANK.search(body)
            if sh and blank and blank.start() < sh.start():
                sh = None                                  # "[●] Equity Shares of ₹10 each": the count isn't set yet
            shares = int(sh.group(1).replace(",", "")) if sh else None
            amount = round(float(rs.group(1).replace(",", "")) * D.TO_CRORE[rs.group(2).lower()], 2) if rs else None
            if key in ("before", "after"):
                if shares:
                    got[key] = shares
            elif shares or amount:
                rows.append({"key": key, "label": label, **({"shares": shares} if shares else {}), **({"amount": amount} if amount else {})})
        for r in rows:
            if r["key"] in CATS and (c := _category(pages, r["key"])):
                r.update(c)
        for key in CATS:
            if key not in {r["key"] for r in rows} and (c := _category(pages, key)):
                rows.append({"key": key, "label": next(lb for k, _, lb in OFFER_LINES if k == key), **c})
        if rows or got:
            if got.get("after") and got.get("before") and got["after"] < got["before"]:
                got.pop("after")
            return {"page": i + 1, "rows": rows, **got}
    return None


# ---------- what the promoters and sellers paid for their shares ----------
COST_HEAD = re.compile(r"average cost of (?:acquisition|acquiring)", re.I)
COST_ONLY = re.compile(r"^(?:\d{1,2}[.)]\s*)?(?P<name>[A-Z][A-Za-z.&' ()-]{4,70}?)[*^#]*\s+(?P<cost>Nil|Negligible|\d[\d,]*\.\d+)\s*[#^*@]*$")
COST_ROW = re.compile(r"^(?P<name>.*?)\s*(?P<shares>(?<!\d)(?<!\d,)\d[\d,]{3,})\s*[#^*]*\s+(?P<cost>Nil|Negligible|[\d,]+(?:\.\d+)?)\s*[#^*@]*(?:\s+(?P<third>Nil|Negligible|N\.?A\.?|-|[\d,]+(?:\.\d+)?)\s*[#^*@]*)?$", re.I)
COST_PAIR = re.compile(r"\s\d[\d,]{3,}\s*[#^*]*\s+(?:Nil|Negligible|[\d,]+(?:\.\d+)?)", re.I)
ROLE = re.compile(r"\b(Promoter Group Selling(?: Shareholders?)?|Promoter Selling(?: Shareholders?)?|(?:Other|Investor|Individual|Corporate) Selling(?: Shareholders?)?|Promoter Group|Promoter)\s*$", re.I)
NOT_NAME = re.compile(r"\b(?:shares?|cost|acquisition|name|number|face value|classification|equity|portion|offer price|issue price|details|table|total|selling shareholders?|promoters?)\b", re.I)


def _cost_column(text: str) -> str:
    """Where a row's cost stands after its share count: "only" (nothing else), "first" (another figure follows) or "second" (a percentage
    comes before it). Read from the table's own heading, which runs to its first row."""
    starts = ((text.rfind("\n", 0, m.start()) + 1, m.start()) for m in COST_PAIR.finditer(text))
    row = next((a for a, b in starts if re.search(r"[A-Za-z]", text[a:b])), None)       # the first line with a name, then a share count and a cost
    head = flat(text[:row] if row is not None else text[:900])
    head = head[max((h.start() for h in re.finditer(r"\bName\b", head)), default=0):]
    cost, pct = re.search(r"average cost", head, re.I), re.search(r"percentage|\(%\)|% of", head, re.I)
    if pct:
        return "second" if cost and pct.start() < cost.start() else "first"
    return "first" if len(re.findall(r"average cost", head, re.I)) > 1 else "only"


def _same(a: str, b: str) -> bool:
    x, y = ({w for w in re.findall(r"[a-z]+", t.lower()) if len(w) > 2} for t in (a, b))
    return bool(x and y) and len(x & y) >= min(2, len(x), len(y))


def cost_paid(pages: list[str], people: list[str] | None = None) -> dict | None:
    """The document's table of what each promoter and selling shareholder paid for a share on average: {"page", "rows": [{name, role?,
    shares, cost}]}. A "Nil" cost (bonus shares, a gift) is 0."""
    best = None
    for i, pg in enumerate(pages):
        for m in COST_HEAD.finditer(pg):
            rows, buf, role, quiet = [], [], None, 0
            per_share = bool(re.search(r"\(in\s*(?:₹|Rs)", pg[m.start(): m.start() + 900])) and not re.search(r"\bperiod\b", pg[m.start(): m.start() + 700], re.I)
            order = _cost_column(pg[m.start():])
            for ln in (pg[m.start():] + ("\n" + pages[i + 1][:1500] if i + 1 < len(pages) and m.start() > len(pg) - 700 else "")).split("\n")[1:70]:
                ln = flat(ln)
                if not ln:
                    continue
                if re.match(r"^(?:\*|#|\^|As certified|Note|\d+\.\s+[A-Z][a-z]+ (?:operate|are|have|business))", ln) and rows:
                    break
                if re.fullmatch(r"(?:Promoters?|Selling Shareholders?|Promoter Group|(?:Promoter|Other|Investor) Selling Shareholders?)(?: \([^)]*\))?", ln, re.I):
                    role, buf = ln, []
                    continue
                c = COST_ROW.match(ln)
                only = COST_ONLY.match(ln) if not c and per_share else None
                if only and not NOT_NAME.search(only["name"]):
                    buf, quiet = [], 0
                    rows.append({"name": flat(only["name"]), "cost": num("0" if only["cost"].lower() == "negligible" else only["cost"]), **({"role": role} if role else {})})
                    continue
                if c:
                    name = flat(" ".join(buf + [c["name"]]))
                    buf, quiet = [], 0
                    name = re.sub(r"^\d{1,2}[.)]\s*", "", name)
                    name = re.sub(r"\s+(?:1|2|5|10)$", "", name)                 # the face value's own column
                    r = ROLE.search(name)
                    kind = r.group(1) if r else role
                    if r:
                        name = name[: r.start()]
                    name = name.strip(" ,^*#")
                    # which figure is the cost: a share-holding percentage may stand before it, and the last year's own average after it
                    paid = c["cost"] if (order == "only" and not c["third"]) or (order == "first" and c["third"]) else c["third"] if order == "second" else None
                    if paid is not None and 3 <= len(name) <= 80 and re.match(r"[A-Z]", name) and not NOT_NAME.search(name) and not re.search(r"[\d@:]", name):
                        rows.append({"name": name, "shares": int(c["shares"].replace(",", "")), "cost": num("0" if paid.lower() == "negligible" else paid),
                                     **({"role": flat(kind)} if kind else {})})
                    continue
                if rows:
                    quiet += 1
                    if quiet > 6:
                        break
                if len(ln) < 60 and not NOT_NAME.sub("", ln).strip(" ()₹*#/-inperonafullydilutedbasisof.") == "" and not ln.endswith("."):
                    r = re.fullmatch(r"(?:Promoter Group Selling|Promoter Selling|Promoter Group|Shareholders?)", ln, re.I)
                    buf = (buf + [ln])[-5:] if (r or not NOT_NAME.search(ln)) and re.match(r"(?:\d{1,2}[.)]\s*)?[A-Z]", ln) else []
                else:
                    buf = []
            if people and not any(_same(r["name"], p) for r in rows for p in people):
                continue                                   # a table of other holders, or of transactions
            if len(rows) > len((best or {}).get("rows", [])) and len({r["name"] for r in rows}) == len(rows):
                best = {"page": i + 1, "rows": rows}
    return best


# ---------- balance sheet, profit and loss, cash flow ----------
NET, END = r"\bnet\s+cash\b.{0,70}\b", r"\W*(?:\([A-Z]\))?\W*$"        # the total's own line, not the heading over it
LINES = (
    ("assets", "Total assets", re.compile(r"^total assets\b", re.I), None),
    ("equity", "Shareholders' money (total equity)", re.compile(r"\btotal equity\b", re.I), re.compile(r"liabilities|attributable", re.I)),
    ("pbt", "Profit before tax", re.compile(r"\bprofit\s*/?\s*(?:\(loss\)\s*)?before tax\b", re.I), re.compile(r"exceptional|share of", re.I)),
    ("depreciation", "Depreciation", re.compile(r"\bdepreciation (?:and|&) amorti[sz]ation", re.I), None),
    ("interest", "Finance costs", re.compile(r"\bfinance costs?\b", re.I), re.compile(r"paid|before", re.I)),
    ("cash_ops", "Cash from running the business", re.compile(NET + r"operating\s+activities" + END, re.I), None),
    ("cash_invest", "Cash from investing", re.compile(NET + r"investing\s+activities" + END, re.I), None),
    ("cash_finance", "Cash from financing", re.compile(NET + r"financing\s+activities" + END, re.I), None),
)
CHANGE = ("change", "", re.compile(r"\bnet\s+(?:increase|decrease|change)\b.{0,60}\bcash\b", re.I), None)


def _cash_adds_up(rows: list[dict]) -> bool:
    """The three cash lines add up to the document's own change in cash (to a tenth), when it gives all four: a line read from the wrong
    row would not."""
    v = {r["key"]: r["values"] for r in rows}
    if not all(k in v for k in ("cash_ops", "cash_invest", "cash_finance", "change")):
        return True
    return all(abs(sum(v[k][i] for k in ("cash_ops", "cash_invest", "cash_finance")) - v["change"][i]) <= max(0.1, 0.1 * abs(v["change"][i])) for i in range(3))


SHEETS = re.compile(r"assets and liabilities|balance sheet|profit and loss|cash flows?", re.I)


def statements(pages: list[str], fin: dict | None = None) -> dict | None:
    """The main lines of the restated balance sheet, profit and loss and cash flow, for the last three full years: {"unit", "years",
    "rows": [{key, label, page, values}]}. The summary tables put the part year first and end with the three years, so the last three
    figures of a line are the years; a page whose header doesn't end in the same three years is not read."""
    start = next((i for i, p in enumerate(pages) if re.search(r"^[^\S\n]{0,60}SUMMARY (?:OF )?(?:THE )?(?:RESTATED )?(?:CONSOLIDATED )?FINANCIAL (?:INFORMATION|STATEMENTS)\s*$", p, re.M)
                  and not re.search(r"\.{4,}", p[:300])), None)
    if start is None:
        return None
    want = [int(y.split()[-1]) for y in (fin or {}).get("years", [])]
    month = (fin or {}).get("years", [""])[0].split(" ")[0]
    rows, seen, unit = [], set(), None
    for i in range(start, min(len(pages), start + 14)):
        pg = pages[i]
        head = flat(pg[:1300])
        if not SHEETS.search(head):
            continue
        first = re.search(r"^[^\S\n]{0,60}(?:[A-Z0-9]{1,3}[.)]?\s+)?(?:ASSETS|Non\s*[-–]?\s*current assets|Revenue|Income|CASH FLOWS? FROM)\b", pg[60:], re.M | re.I)
        top = flat(pg[: 60 + first.start()] if first else pg[:900])
        um = D.UNIT.search(top)
        u = next((g for g in um.groups() if g), "").lower() if um else unit
        years = [int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", top)][-3:]
        if u not in D.TO_CRORE or len(years) < 3 or years[0] - 1 != years[1] or years[1] - 1 != years[2] or (want and years != want):
            continue
        unit, want = u, years
        month = month or ("Mar" if re.search(r"March|\.03\.|Fiscal", top) else "")
        for label, vals in D.table_rows(pg):
            label = label[-110:].strip()
            for key, name, pat, skip in (*LINES, CHANGE):
                if key in seen or not pat.search(label) or (skip and skip.search(label)) or any(v is None for v in vals[-3:]):
                    continue
                seen.add(key)
                rows.append({"key": key, "label": name, "page": i + 1, "values": [round(v * D.TO_CRORE[u], 2) for v in vals[-3:]]})
                break
    rows = [r for r in rows if r["key"] != "change"] if _cash_adds_up(rows) else [r for r in rows if not r["key"].startswith("cash") and r["key"] != "change"]
    if not rows or not month:
        return None
    order = [k for k, *_ in LINES]
    return {"unit": "₹ crore", "years": [f"{month} {y}" for y in want], "rows": sorted(rows, key=lambda r: order.index(r["key"]))}


# ---------- contingent liabilities ----------
def _parts(text: str, count: int, total: float) -> list[tuple[str, float]]:
    """The lines a total is made of, in the newest column: kept only when they add up to it."""
    out, buf = [], ""
    for ln in text.split("\n"):
        ln = flat(ln)
        m = re.match(rf"^(?P<label>.*?)\s*(?P<nums>(?<![\d,])(?:(?:[\d,]+(?:\.\d+)?|-)(?:\s+|$)){{{count}}})$", ln)
        label = flat(f"{buf} {m['label']}") if m else ""
        if m and len(re.sub(r"[^A-Za-z]", "", label)) >= 3 and not re.match(r"^(?:20\d\d\s*)+$", ln):
            v, buf = num(m["nums"].split()[0]), ""
            if v:
                label = re.split(r"(?:20\d\d|Contingent liabilities(?: \([A-Z]\))?|\bto\b the extent)\s+(?=[A-Z(])", label)[-1]
                label = re.sub(r"^[IVX]+\.\s*Contingent Liabilities\s*", "", label, flags=re.I)
                out.append((re.sub(r"^\(?[a-z0-9]{1,3}[.)]\s*", "", label).strip(" ;:*#^")[:140], v))
        else:
            buf = flat(f"{buf} {ln}")[-240:]
    if any(re.search(r"%|\bAmount\b|\d\.\d\d|\bNil\b|\bParticulars\b", lb) for lb, _ in out):
        return []                                        # the heading or another line ran into it
    return out if out and abs(sum(v for _, v in out) - total) <= max(0.02, 0.01 * total) else []


def contingent(pages: list[str]) -> dict | None:
    """The total of the summary table of contingent liabilities, at the newest date it gives: {"page", "amount", "on"}."""
    for i, pg in enumerate(pages):
        m = re.search(r"summary of (?:the |our )?contingent liabilities|contingent liabilities (?:as at|as of|as on)", pg, re.I)
        if not m or re.search(r"\.{4,}", pg[:300]):
            continue
        body = pg[m.start():]
        um = D.UNIT.search(flat(body[:900]))
        unit = next((g for g in um.groups() if g), "").lower() if um else ""
        tot = re.search(r"^[^\S\n]{0,60}(?:Grand )?Total(?: contingent liabilities)?(?: \([A-Z]\))?\s+((?:[\d,]+(?:\.\d+)?|-)(?:\s+(?:[\d,]+(?:\.\d+)?|-))*)\s*$", body, re.M | re.I)
        dates = D._year_ends(flat(body[: tot.start()])) if tot else []
        dates = [d for d in dates if 2000 < d[2] < 2100]
        if not tot or unit not in D.TO_CRORE or not dates:
            continue
        amount = num(tot.group(1).split()[0])
        if amount is None:
            continue
        # a table's first column is its newest date: the table must say so itself
        newest = max(dates, key=lambda d: d[2])
        count = len(tot.group(1).split())
        if count == 1 or dates[0][2] == newest[2]:
            on = dates[0] if count > 1 else dates[-1]
            rows = _parts(body[: tot.start()], count, amount)
            return {"page": i + 1, "amount": round(amount * D.TO_CRORE[unit], 2), "on": f"{on[1]} {on[0]} {on[2]}",
                    **({"rows": [{"label": lb, "amount": round(v * D.TO_CRORE[unit], 2)} for lb, v in rows]} if rows else {})}
    return None


# ---------- court and tax cases ----------
WHO = re.compile(r"^(?:Litigations?|Proceedings?|Cases?) (?:involving|against|by) (?:our |the )?(.+?)$", re.I)
KINDS = (("criminal", "Criminal", r"criminal"), ("civil", "Civil", r"civil|other material|material litigation"), ("regulator", "By a regulator", r"statutory|regulatory"),
         ("discipline", "Discipline by SEBI or an exchange", r"disciplinary"), ("tax", "Tax", r"\btax"))
CELL = r"(?:Nil|N\.?A\.?|–|-|[\d,]+(?:\.\d+)?)(?:\(\d\)|[\^#*@$&])*"
CASE = re.compile(r"^(?P<label>.*?)\s*(?P<n>Nil|NA|N\.A\.|–|-|\d{1,5})\s*[#^*]*\s+(?P<amt>Nil|NA|N\.A\.|–|-|Negligible|Not (?:quantifiable|ascertainable)|[\d,]+(?:\.\d+)?)\s*[#^*]*$", re.I)


def cases(pages: list[str]) -> dict | None:
    """The table of cases still open that the risk factors carry: {"page", "rows": [{who, kind, label, side, count, amount}]}, only the
    kinds with at least one case (and "none" when every line says nil). Two layouts: one line a kind with a count and an amount, and
    one line a party with a count for each kind."""
    for i, pg in enumerate(pages):
        m = re.search(r"summary of (?:the )?(?:our )?(?:pending |material )?(?:outstanding |pending )?(?:legal )?(?:and )?(?:other )?(?:material )?(?:litigations?|legal|proceedings)", pg, re.I)
        table = re.search(r"^[^\S\n]{0,60}Name(?: of (?:the )?(?:entity|individual)s?(?:\([\d*]+\))?)?\b", pg, re.I | re.M) if re.search(r"criminal\s+proceedings", pg, re.I) and re.search(r"disciplinary", pg, re.I) else None
        if not m and not table:
            continue
        body = pg[m.start() if m else table.start():]
        um = D.UNIT.search(flat(body[:1500]))
        unit = next((g for g in um.groups() if g), "").lower() if um else ""
        got = _cases_down(body, unit) or _cases_across(body, unit)
        if got is not None:
            return {"page": i + 1, "rows": got[0], "lines": got[1]}
    return None


def _kind(label: str) -> tuple[str, str] | None:
    return next(((k, name) for k, name, pat in KINDS if re.search(pat, label, re.I)), None)


def _case_row(who: str, label: str, n: float | None, amt: float | None, unit: str) -> dict:
    kind = _kind(label)
    side = "against" if re.search(r"\bagainst\b", label, re.I) else "by" if re.search(r"\bby (?:our|the)\b", label, re.I) else None
    return {"who": who, "kind": kind[0], "label": kind[1], "count": int(n or 0), **({"side": side} if side and kind[0] in ("criminal", "civil") else {}),
            **({"amount": round(amt * D.TO_CRORE[unit], 2)} if amt else {})}


def _who(text: str) -> str:
    t = re.sub(r"\s*\(.*$", "", flat(text)).strip(" *#").lower()
    return "Company" if "company" in t and "group" not in t else "Promoters" if "promoter" in t else "Directors" if "director" in t else \
        "Subsidiaries" if "subsidiar" in t else "Group companies" if "group" in t else "Senior staff" if re.search(r"kmp|smp|\bsms?\b|managerial|senior", t) else t[:40].capitalize()


def _cases_down(body: str, unit: str) -> tuple[list[dict], int] | None:
    who, buf, rows, lines = None, "", [], 0
    for ln in body.split("\n"):
        ln = flat(ln)
        if not ln:
            continue
        w = WHO.match(ln)
        if w and not re.search(r"\d$|Nil$", ln):
            who, buf = _who(w.group(1)), ""
            continue
        if who is None:
            continue
        if re.match(r"^[*#^]", ln) or (lines and len(ln) > 110):
            break
        c = CASE.match(ln)
        if not c:
            buf = f"{buf} {ln}"[-160:]
            continue
        label, buf = flat(f"{buf} {c['label']}"), ""
        n = num(c["n"])
        if not _kind(label) or (n is None and not re.match(r"N\.?A", c["n"], re.I)):
            continue
        lines += 1
        if n:
            rows.append(_case_row(who, label, n, num(c["amt"]), unit))
    return (rows, lines) if lines >= 4 and (unit in D.TO_CRORE or not any(r.get("amount") for r in rows)) else None


def _cases_across(body: str, unit: str) -> tuple[list[dict], int] | None:
    head = re.search(r"^[^\S\n]{0,60}Name(?: of (?:the )?(?:entity|individual)s?(?:\([\d*]+\))?)?(?=\s)", body, re.I | re.M)
    first = re.search(r"^[^\S\n]{0,60}(?:Company|Our Company)\s*$", body[head.end():], re.M | re.I) if head else None
    if not first or unit not in D.TO_CRORE:
        return None
    top = flat(body[head.end(): head.end() + first.start()])
    kinds = sorted(((m.start(), k) for k, _, pat in KINDS if (m := re.search(r"criminal" if k == "criminal" else r"\btax\b" if k == "tax" else r"statutory|regulatory" if k == "regulator"
                                                                             else r"disciplinary" if k == "discipline" else r"(?:other )?(?:material|civil)", top, re.I))))
    cols = [k for _, k in kinds]
    if len(cols) < 4 or not re.search(r"(?:aggregate|amount)", top, re.I):
        return None
    names = {k: n for k, n, _ in KINDS}
    buf, rows, lines = "", [], 0
    for ln in body[head.end() + first.start():].split("\n"):
        ln = flat(ln)
        if re.match(r"^[*#^@]", ln):
            break
        tail = re.search(rf"(?:(?<=\s)|^)(?:{CELL}(?:\s+|$)){{2,12}}$", ln, re.I)
        cells = [re.sub(r"\(\d\)|[\^#*@$&]", "", c) for c in tail.group(0).split()] if tail else []
        text = flat(ln[: tail.start()]) if tail else ln
        if len(cells) != len(cols) + 1:
            buf = f"{buf} {ln}"[-80:]
            if lines and len(ln) > 90:
                break
            continue
        label, buf = flat(f"{buf} {text}"), ""
        side = "against" if re.search(r"\bagainst\b", label, re.I) else "by" if re.search(r"\bby\b", label, re.I) else None
        lines += 1
        who = _who(re.sub(r"^.*\b(?:by|against)\b", "", label, flags=re.I) or label)
        filled = [(k, num(c)) for k, c in zip(cols, cells) if num(c)]
        amt = num(cells[-1])
        for k, n in filled:
            # the table gives one amount for the party's cases together: it goes with the kind only when there is one kind
            rows.append({"who": who, "kind": k, "label": names[k], "count": int(n), **({"side": side} if side and k in ("criminal", "civil") else {}),
                         **({"amount": round(amt * D.TO_CRORE[unit], 2)} if amt and len(filled) == 1 else {})})
    return (rows, lines) if lines >= 2 else None


# ---------- who runs the issue ----------
FIRM = re.compile(r"(?<![A-Za-z0-9])((?:[A-Z0-9][\w.&()'’-]{0,40}|&|and|of)(?:\s+(?:[A-Z0-9(][\w.&()'’-]{0,40}|&|and|of|Capital)){0,8}?\s+(?:Limited|LLP|Ltd\.?))(?![\w])")
MAIL = re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,6}")
PHONE = re.compile(r"(?:Tel(?:ephone)?(?: No)?\.?|Phone)\s*(?:No\.?|Number)?\s*[:.+]*\s*(\+?\(?[\d][\d ()/-]{8,20}\d)", re.I)


def _firms(text: str) -> list[str]:
    t = re.sub(r"[^\s@]{1,64}@\S+|\+?\d[\d ()/-]{7,}\d", " | ", text)
    t = re.sub(r"\((?:formerly|erstwhile)[^)]*\)", " ", flat(t), flags=re.I)
    out = []
    for m in FIRM.finditer(t):
        n = re.split(r"\b(?:PERSONS?|Persons?)\(?[sS]?\)?\s|\b(?:E-?MAIL|E-?mail|TELEPHONE|Telephone)\s", flat(m.group(1)))[-1]
        n = re.sub(r"^(?:(?:Name|Names|Logo|Logos|Contact|Person|Persons|Telephone|Email|E-mail|E-MAIL|EMAIL|ID|TELEPHONE|TEL|AND|and|of|OF|the|THE|Built|Offer|Issue|BUILT|OFFER|ISSUE|LEAD|BOOK|RUNNING|Book|Running|Lead|NAME|LOGO|LOGOS|CONTACT|PERSON|Registrar|REGISTRAR|BRLM|BRLMS|BRLMs|Manager|Managers|MANAGER|MANAGERS|to|TO|&)\s+)+", "", n)
        if 6 <= len(n) <= 80 and len(n.split()) >= 2 and re.match(r"[A-Z0-9]", n) and not re.search(r"Prospectus|Stock Exchange|\bBSE\b|\bNSE\b", n):
            out.append(n)
    seen: set[str] = set()
    return [n for n in out if not (n.lower() in seen or seen.add(n.lower()))]


def handlers(pages: list[str]) -> dict | None:
    """The lead managers and the registrar in the cover pages' own table: {"page", "managers": [...], "registrar", "registrar_email",
    "registrar_phone"}."""
    for i in range(min(6, len(pages))):
        pg = pages[i] + "\n" + (pages[i + 1] if i + 1 < len(pages) else "")
        m = re.search(r"LEAD MANAGERS?(?: TO THE (?:OFFER|ISSUE))?\s*:?", pg)
        r = re.search(r"^[^\S\n]{0,60}REGISTRAR TO THE (?:OFFER|ISSUE)", pg[m.end():], re.M) if m else None
        if not r:
            continue
        # side by side ("BOOK RUNNING LEAD MANAGER  REGISTRAR TO THE ISSUE" on one line): the two can't be told apart here
        between, after = pg[m.end(): m.end() + r.start()], pg[m.end() + r.end():]
        after = re.split(r"\n[^\S\n]{0,60}(?:BID|ANCHOR|OFFER|ISSUE)\b[^\n]*(?:PERIOD|PROGRAMME|PORTION|OPENS|DATE)", after, maxsplit=1)[0][:1200]
        names, reg = _firms(between), _firms(after)
        if not names and not reg:
            continue
        if len(names) < len(set(MAIL.findall(flat(between)))):
            names = []                                     # a manager whose name the rule missed: the list would be short
        mail, tel = MAIL.search(flat(after)), PHONE.search(flat(after))
        return {"page": i + 1 + (m.start() > len(pages[i])), **({"managers": names[:16]} if names else {}), **({"registrar": reg[0]} if reg else {}),
                **({"registrar_email": mail.group(0)} if mail and reg else {}), **({"registrar_phone": flat(tel.group(1).split("/")[0])} if tel and reg else {})}
    return None


# ---------- the document's own sentences ----------
PART = r"(?:(?!\.\s).)"                       # inside one sentence
SAYS = (
    ("orders", "Order book", re.compile(rf"\border book\b{PART}{{0,120}}(?:₹|Rs\.?)\s?[\d,.]+\s*(?:million|crores?|lakhs?)|(?:₹|Rs\.?)\s?[\d,.]+\s*(?:million|crores?|lakhs?){PART}{{0,60}}\border book\b", re.I), None),
    ("customers", "Largest customers", re.compile(rf"\b(?:top|largest)\s+(?:\w+\s+)?(?:\(?\d+\)?\s+)?customers?\b{PART}{{0,260}}\d%", re.I), None),
    ("suppliers", "Largest suppliers", re.compile(rf"\b(?:top|largest)\s+(?:\w+\s+)?(?:\(?\d+\)?\s+)?suppliers?\b{PART}{{0,260}}\d%", re.I), None),
    ("capacity", "Capacity", re.compile(rf"\binstalled\s+(?:\w+\s+){{0,3}}capacity\s+(?:of|was|is|stood)\b{PART}{{0,60}}\d", re.I), re.compile(r"solar|wind|proposed|industry|india['’]s", re.I)),
    ("staff", "Staff", re.compile(r"\b(?:we|company|and its subsidiar\w+)\b.{0,40}\b(?:had|have|has|employed)\s+(?:a total of |a workforce of |an aggregate of |over |approximately )?[\d,]+\s+(?:\w+[- ]?){0,3}employees\b", re.I),
     re.compile(r"team|department|division|trained|insur|sales", re.I)),
    ("dividend", "Dividends", re.compile(rf"\bcompany\b{PART}{{0,60}}\b(?:not (?:declared|paid)|not .{{0,20}}(?:declared|paid))\b{PART}{{0,60}}\bdividends?\b|\bdividends?\b{PART}{{0,60}}\bhas(?: not)? been (?:declared|paid)", re.I),
     re.compile(r"may not be able", re.I)),
    ("pre_ipo", "Shares sold just before the IPO", re.compile(rf"\bpre[- ](?:ipo|offer|issue) placement\b{PART}{{0,160}}", re.I), re.compile(r"\bshall\b|if any|means|decide|“|please|allot", re.I)),
)
OWN = re.compile(r"^(?:\W*(?:\d{1,3}\W+)?)(?=[A-Z])")
HEADING = re.compile(r"^(?:Details of |Please refer )?[A-Z][\w -]{2,60}?\s(?=(?:As (?:of|on|at) [A-Z\d]|Our Company (?:does|has|is|had)|We (?:have|had)))")
TABLE = re.compile(r"\bS(?:r|l)?\. ?No\b|Particulars|(?:\s[\d,]+(?:\.\d+)?){4}")


def sentences(page: str) -> list[str]:
    t = re.sub(r"\s+([.,;%])", r"\1", flat(re.sub(r"<<\d+>>", " ", page)))
    return re.split(r"(?<=[a-z0-9)%”\"])\.\s+(?=[A-Z“\"(])", t)


def tidy(s: str) -> str:
    """The sentence without what the page's layout put before or after it: a line number, a heading, the next item's number."""
    s = re.sub(r"\.\s*\d{1,3}\.?$", ".", OWN.sub("", s).strip())
    s = re.sub(r"^Please refer .{0,300}?\bRHP\.\s+(?:Further, )?(?=\w)", "", s)
    s = HEADING.sub("", s)
    return s[:1].upper() + s[1:].rstrip(". ") + "."


def says(pages: list[str]) -> list[dict]:
    """The document's own words on what it has no fixed table for: [{key, label, page, text}], the first sentence that gives each with
    its figure. Quoted as printed, so nothing is worked out."""
    out, done = [], set()
    for i, pg in enumerate(pages):
        if i < 20:                                         # the cover, the contents and the definitions
            continue
        for s in sentences(pg):
            if not 30 <= len(s) <= 520:
                continue
            for key, label, pat, skip in SAYS:
                if key in done or not pat.search(s) or (skip and skip.search(s)) or TABLE.search(s):
                    continue
                done.add(key)
                out.append({"key": key, "label": label, "page": i + 1, "text": tidy(s)})
    order = [k for k, *_ in SAYS]
    return sorted(out, key=lambda r: order.index(r["key"]))


def read(pages: list[str], fin: dict | None = None, people: list[str] | None = None) -> dict:
    """Everything above, each on its own: a rule that fails on one document leaves out its own fact only."""
    out: dict = {}
    for key, fn in (("split", lambda: offer_split(pages)), ("cost", lambda: cost_paid(pages, people)), ("statements", lambda: statements(pages, fin)),
                    ("contingent", lambda: contingent(pages)), ("cases", lambda: cases(pages)), ("handlers", lambda: handlers(pages)), ("says", lambda: says(pages))):
        try:
            got = fn()
        except (ValueError, IndexError, KeyError, TypeError):
            got = None
        if got:
            out[key] = got
    return out


# ---------- a US prospectus ----------
US_PAGE = re.compile(r"\n[^\S\n]{0,60}(\d{1,3}|F-\s?\d{1,3})\s*\n\s*Table of [Cc]ontents")
MONEY = r"\$\s*([\d,]+(?:\.\d+)?)"


def us_page(text: str, at: int) -> int | None:
    """The page a place in the document is on: the number printed at the foot of its page."""
    m = US_PAGE.search(text, at)
    return int(m.group(1)) if m and m.group(1).isdigit() and m.start() - at < 9000 else None


def _count(s: str | None) -> int | None:
    return int(s.replace(",", "")) if s and s.replace(",", "").isdigit() else None


def _us_terms(text: str) -> dict:
    cover, out = flat(text[:9000]), {}
    m = re.search(rf"[Uu]nderwriting (?:discounts?|commissions?)(?: and (?:commissions|discounts))?\s*(?:\(\d\))?\s*{MONEY}\s*{MONEY}", cover)
    if m:
        out["discount"], out["discount_total"] = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
    m = re.search(rf"[Pp]roceeds,?(?: before expenses,?)? to (?:us|[A-Z][^$]{{2,60}}?),?(?: before expenses)?\s*(?:\(\d\))?\s*{MONEY}\s*{MONEY}", cover)
    if m:
        out["net_total"] = float(m.group(2).replace(",", ""))
    m = re.search(r"(?:option|right)\b[^.]{0,120}\bpurchase (?:up to )?(?:an additional )?([\d,]{5,})\s+(?:additional )?(?:shares|ADSs|units|common shares|ordinary shares|American)", cover)
    if m:
        out["option"] = _count(m.group(1))
    m = re.search(r"outstanding\s+immediately after (?:this|the) offering\s+([\d,]{6,})\s", flat(text[:260000]), re.I)
    if m:
        out["after"] = _count(m.group(1))
    m = re.search(r"outstanding\s+immediately after (?:this|the) offering is based on ([\d,]{6,})\s", flat(text[:260000]), re.I)
    if m:
        out["before"] = _count(m.group(1))
    m = re.search(r"\bfor (?:a period of )?(\d{2,3}) days (?:following|after|from) the date of this prospectus", flat(text))
    if m and 30 <= int(m.group(1)) <= 730:
        out["lockup_days"] = int(m.group(1))
    return out


def _us_banks(text: str) -> list[str]:
    """The underwriters as the foot of the cover lists them: one name a line, between the delivery line and the prospectus's date."""
    m = re.search(r"(?:expects?|expected) to deliver[^\n]{0,400}(?:\n[^\n]{0,400}?)??\n", text[:12000])
    if not m:
        return []
    out = []
    for ln in text[m.end(): m.end() + 1500].split("\n"):
        ln = flat(ln)
        if re.search(r"\b20\d\d\b|[Tt]able of [Cc]ontents", ln):
            return [n for n in out if n][:30]
        if re.search(r"(?i)book-?running|co-?manager|joint|lead manager|sole|global coordinator", ln) or not re.search(r"[A-Za-z]{2}", ln):
            continue
        if len(ln) > 60 or ln.endswith("."):
            return []
        out.append(ln)
    return []


def _us_risks(text: str) -> list[dict]:
    m = next((m for m in re.finditer(r"(?im)^\s*(?:Summary of (?:the )?(?:principal |material |key )?risks?(?: factors?)?(?: related to [a-z ]+| associated with [a-z ]+)?|Risk factors? summary|Summary risk factors)\s*$", text) if m.start() > 4000), None)
    if not m:
        return []
    out, last = [], m.end()
    for b in re.finditer(r"(?m)^[^\S\n]{0,60}[•●·]\s*\n?\s*([^\n]{30,700})", text[m.end(): m.end() + 14000]):
        at = m.end() + b.start()
        between = text[last: at]
        if out and re.search(r"(?m)^\s*(?:Corporate [Ii]nformation|Implications of being|The offering|Our corporate|Channels for)\b", between):
            break
        last = m.end() + b.end()
        t = re.sub(r"[;.,]?\s*(?:and|or)?\s*$", "", flat(b.group(1)))
        page = us_page(text, at)
        out.append({"n": len(out) + 1, **({"page": page} if page else {}), "text": t[:1].upper() + t[1:] + "."})
        if len(out) >= 60:
            break
    return out


US_SAYS = (
    ("customers", "Largest customers", re.compile(rf"\b(?:top|largest)\s+(?:\w+\s+){{0,2}}customers?\b{PART}{{0,260}}\d%|\bcustomers?\b{PART}{{0,60}}\baccounted for\b{PART}{{0,120}}\d%", re.I), None),
    ("staff", "Staff", re.compile(r"\bAs of [A-Z][a-z]+ \d{1,2}, 20\d\d,? we (?:had|employed)\b.{0,40}?\b[\d,]+\s+(?:\w+[- ]?){0,3}employees\b"), None),
    ("dividend", "Dividends", re.compile(rf"\bWe have (?:never|not)\b{PART}{{0,60}}\b(?:declared|paid)\b{PART}{{0,60}}\bdividends?\b"), None),
)


def _us_says(text: str) -> list[dict]:
    t, out = flat(text[20000:]), []
    for key, label, pat, _ in US_SAYS:
        m = pat.search(t)
        if not m:
            continue
        start = max(t.rfind(". ", 0, m.start() + 1), t.rfind(" • ", 0, m.start() + 1), -2) + 2
        end = re.compile(r"\.(?=\s+[A-Z“]|\s*$)").search(t, m.end())
        s = flat(t[start: end.end() if end else m.end()])
        s = s[s.find(m.group(0)[:12]):] if len(s) > 420 and m.group(0)[:12] in s else s
        s = re.sub(r"\b\d{1,3} Table of Contents ", "", s)
        if 30 <= len(s) <= 620:
            i = text.find(m.group(0)[:30], 20000)
            page = us_page(text, i) if i > 0 else None
            out.append({"key": key, "label": label, **({"page": page} if page else {}), "text": s})
    return out


CELLS = r"((?:\s*\$?\s*(?:\(?\s*[\d,]+(?:\.\d+)?\s*\)?|[—–-](?=\s))){%d})"
US_ROWS = (("revenue", "Revenue", r"(?:Total (?:net )?revenues?|Net revenues?|Revenues?(?:, net)?|Collaboration revenue|Net sales|Total net sales)"),
           ("operating", "Operating result", r"(?:(?:Income|Loss|\(Loss\) income|Income \(loss\)|Operating (?:income|loss)) from operations|Operating (?:income|loss|\(loss\) income|income \(loss\)))"),
           ("profit", "Net income (or loss)", r"Net (?:income|loss|\(loss\) income|income \(loss\)|loss and comprehensive loss)"))


def _us_fin(text: str) -> dict | None:
    """The summary statements of operations: the full years only, in $ million: the shape of the Indian table (ipo_docs.financials)."""
    for h in re.finditer(r"(?im)^[^\S\n]{0,60}Summary (?:historical )?(?:consolidated |combined )?(?:and other )?(?:financial|operating)[^\n]{0,60}\s*$", text):
        if h.start() < 4000:
            continue
        body = flat(text[h.end(): h.end() + 14000])
        m = re.search(r"(?:Fiscal )?[Yy]ears? [Ee]nded ([A-Z][a-z]+) \d{1,2},?(.{0,90}?)((?:20\d\d ){2,6})(.{0,120}?)\(?in (thousands|millions)", body + " ")
        if not m:
            continue
        shown = [int(y) for y in m.group(3).split()]
        years = [shown[0]]
        for y in shown[1:]:
            if y != years[-1] - 1:
                break
            years.append(y)
        years = years[:3]
        per = 0.001 if m.group(5) == "thousands" else 1.0
        rows = []
        for key, label, pat in US_ROWS:
            r = re.search(rf"(?<![A-Za-z] )(?:(?<=\s)|^){pat}\s*(?:\(\d\))?{CELLS % len(shown)}(?=\s|$)", body[m.end():])
            if not r:
                continue
            cells = re.findall(r"\(?\s*[\d,]+(?:\.\d+)?|[—–-](?=\s|$)", r.group(1))
            vals = []
            for c in cells[: len(years)]:
                v = num(c.replace("(", "").strip()) if re.search(r"\d", c) else 0.0
                vals.append(None if v is None else round((-v if "(" in c else v) * per, 2))
            if len(vals) == len(years) and None not in vals:
                rows.append({"key": key, "label": label, "values": vals})
        if len(years) >= 2 and rows:
            page = us_page(text, h.start())
            return {"page": page or 0, "unit": "$ million", "years": [f"{m.group(1)[:3]} {y}" for y in years], "rows": rows}
    return None


def us_read(text: str) -> dict:
    """More of a US prospectus: {"us": the terms that belong with us_facts, "risks", "says"}. Each rule on its own, as above."""
    out: dict = {}
    for key, fn in (("us", lambda: _us_terms(text)), ("banks", lambda: _us_banks(text)), ("risks", lambda: _us_risks(text)), ("says", lambda: _us_says(text)),
                    ("financials", lambda: _us_fin(text))):
        try:
            got = fn()
        except (ValueError, IndexError, KeyError, TypeError):
            got = None
        if got:
            out[key] = got
    if out.get("banks"):
        out.setdefault("us", {})["underwriters"] = out.pop("banks")
    return out
