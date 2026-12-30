"""Tax report: capital gains on listed Indian shares, from the user's own tradebooks and tax P&L files, worked out
the way the Income Tax Act does it, as an estimate.

Buys and sales are matched first in, first out, per company; a tax P&L line, a sale already with its own buy, stays
as the broker matched it, unless a tradebook has the same sale and buy. A sale more than 12 months after its buy is long term.
Sales from 23 July 2024 pay the new rates (STCG 20%, LTCG 12.5%); earlier ones the old (15%, 10%). Long-term gains
are exempt up to ₹1.25 lakh a financial year from FY 2024-25 (₹1 lakh before). Shares held on 31 Jan 2018 cost at
least their price that day (grandfathering), and before 1 April 2018 long-term gains were exempt. Buying and selling
the same shares on the same day is intraday (speculative business income), shown apart. A bonus issue adds shares
that cost nothing and are held from the bonus date; a split changes the number of shares, not the cost or the date.

F&O, commodity and currency results (non-speculative business income) are kept as totals per segment and year, not
line by line, and go into the total tax estimate (tax_total.py) with the intraday result and the user's other income.

Stored per user in app_settings (taxlots:<uid>), seen only by that user, and deleted in one step. Facts and
arithmetic on the user's own trades; never a view on what to do."""
import json
import math
import re
from datetime import date, datetime, timedelta, timezone

from . import db, instrument_kinds, tax_total
from .engine.costs import IN_EQUITY_MIS, IN_LTCG, IN_LTCG_EXEMPT, IN_STCG

KEY = "taxlots:"
FMV_KEY = "fmv2018:"              # fmv2018:<symbol> = {"v": the 31 Jan 2018 high a share, or null, "at": when looked up}
RATE_CHANGE = "2024-07-23"        # sales from this day pay the Budget 2024 rates
OLD_STCG, OLD_LTCG, OLD_EXEMPT = 0.15, 0.10, 100000
GF_DATE = "2018-01-31"            # shares held on this day: grandfathered at their price that day
LTCG_START = "2018-04-01"         # long-term gains on listed shares were exempt (section 10(38)) before this
CESS = 0.04
MAX_TRADES = 20000
MAX_FILES = 40
MAX_ROWS = 2000                   # realised lines sent for one year (the CSV has all of them)
EPS = 1e-6

DISCLAIMER = ("An estimate from the files you uploaded and the income you entered, not tax advice. It covers only "
              "the income you enter or import here, for an individual of the age band and residency you choose. Slab "
              "tax depends on your full income, and advance tax and TDS (and TCS) already paid come off only where you "
              "enter them, under Taxes paid. Check it with a chartered accountant (CA) before you file or pay tax.")
SEGMENTS = ("fno", "commodity", "currency")
SEGMENT_NAMES = {"fno": "F&O", "commodity": "Commodity", "currency": "Currency"}
MAX_BUSINESS = 120                # segment-year totals kept (three segments, many years, a few files each)
SETOFF_RULES = [
    "Short-term capital losses can be set off against both short-term and long-term gains.",
    "Long-term capital losses can only be set off against long-term gains.",
    "The long-term exemption (₹1.25 lakh a year from FY 2024-25, ₹1 lakh before) applies to the long-term gains "
    "left after set-off, once per financial year.",
    "Losses left over can be carried forward for 8 years, but only if the return is filed by its due date. "
    "Carried forward, they follow the same two rules.",
    "Capital losses can't be set off against salary or other income.",
    "Intraday (speculative) losses can only be set off against speculative income, and carried forward for 4 years.",
    "F&O, commodity and currency losses (non-speculative business losses) can be set off against any income except "
    "salary in the same year, and carried forward for 8 years against business income.",
]
NOTES = [
    "Rates before 4% cess and any surcharge. Your basic exemption limit and rebate can change the amount.",
    "Buys and sales are matched first in, first out, per company, across every file you uploaded. A sale in both a "
    "tradebook and a tax P&L file is counted once.",
    "Brokerage and other charges in the files are added to the cost or taken off the sale. STT is not deductible from capital gains.",
    "A bonus share costs nothing and is held from the bonus date. A split keeps the cost and the purchase date.",
    "Intraday trades (bought and sold the same day) are speculative business income, taxed at your slab rate. Where the "
    "files have trade times, a sale made before that day's purchase comes out of the shares already held. Intraday STT "
    "is deducted (section 36(1)(xv)): the figure in your file, or 0.025% of the sale value where the file has none.",
    "F&O, commodity and currency trades are non-speculative business income, taxed at your slab rate. The charges in "
    "your broker's file (including STT and CTT, which business income can deduct) are taken off the result.",
    "Losses left over in an earlier year of your files are brought forward into the later years (capital and F&O "
    "losses for 8 years, intraday for 4), as if each return was filed by its due date. Losses from years not in your "
    "files aren't included, unless you upload or enter a filed return: from the year after it, the losses its Schedule "
    "CFL carries forward take the place of those worked out from your files for that year and before.",
    "Turnover is the total of profits and losses, trade by trade. Brokers' summaries often net them per contract "
    "first, which gives a smaller figure; both are shown. Intraday turnover counts each round trip's difference "
    "between sale and purchase before any charge, as the ICAI Guidance Note on Tax Audit counts it; the intraday "
    "profit that is taxed is after the charges and STT.",
    "The estimate is for an individual of the age band and residency you choose (resident and below 60 until you say "
    "otherwise). The 87A rebate, surcharge (with its marginal relief) and cess follow each year's rules; the slab tax "
    "on the rest of your income is only as good as the figure you enter.",
    "It covers only income you enter or import here: house property, foreign income, other capital assets and "
    "anything else not entered aren't in it.",
]


class Lot(dict):
    """An open lot: {d (bought), qty, cost (total, with charges), fmv (31 Jan 2018 value, total), src, bonus}."""


# ---------- dates and rates ----------
def fy_of(d: str) -> int:
    """The financial year a date falls in, by its first year: 2024-07-22 -> 2024 (FY 2024-25)."""
    y, m = int(d[:4]), int(d[5:7])
    return y if m >= 4 else y - 1


def fy_label(y: int) -> str:
    return f"FY {y}-{str(y + 1)[2:]}"


def _date(d: str) -> date:
    return date.fromisoformat(d)


def anniversary(d: str) -> date:
    """12 months after a buy: the same day a year on (29 Feb -> 28 Feb)."""
    b = _date(d)
    try:
        return b.replace(year=b.year + 1)
    except ValueError:
        return b.replace(year=b.year + 1, day=28)


def long_term(buy: str, sell: str) -> bool:
    """Held for more than 12 months: sold after the first anniversary of the buy."""
    return _date(sell) > anniversary(buy)


def long_from(buy: str) -> str:
    """The first day a sale would be long term."""
    return (anniversary(buy) + timedelta(days=1)).isoformat()


def rates(sell: str) -> tuple[float, float]:
    """(short-term rate, long-term rate) for a sale on this day."""
    if sell >= RATE_CHANGE:
        return IN_STCG, IN_LTCG
    return OLD_STCG, (OLD_LTCG if sell >= LTCG_START else 0.0)


def exemption(fy: int) -> float:
    """The long-term exemption for a financial year (none before section 112A, from FY 2018-19)."""
    return float(IN_LTCG_EXEMPT) if fy >= 2024 else float(OLD_EXEMPT) if fy >= 2018 else 0.0


# ---------- the trades, stored ----------
def lot_key(t: dict) -> str:
    """Which company a trade is in: its listed symbol once matched, else its ISIN, else what the file called it."""
    raw = re.sub(r"^(NSE|BSE)[:\s]+|(-EQ|\.NS|\.BO)$", "", str(t.get("symbol") or "").strip().upper())
    return t.get("sym") or t.get("isin") or raw or str(t.get("name") or "").strip().upper()[:40] or "?"


def _dedup(t: dict) -> tuple:
    if t.get("tid"):
        return (t["d"], t["side"], lot_key(t), t["tid"])
    return (t["d"], t["side"], lot_key(t), round(float(t["qty"]), 4), round(float(t["price"]), 4), time_key(t.get("t")))


def time_key(t) -> str:
    """A fill's time as the duplicate check compares it: the time of day on a 12-hour clock, so a fill saved when the
    time was cut to 20 characters ("2025-06-10 02:15:00 " from "... 02:15:00 PM") matches the same fill read now
    ("14:15:00"); the text itself when it has no time."""
    m = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?", str(t or ""))
    if not m or int(m[1]) > 23:
        return str(t or "")[:20]
    return f"{int(m[1]) % 12:02d}:{m[2]}:{int(m[3] or 0):02d}"


def merge(old: list[dict], new: list[dict]) -> tuple[list[dict], int, int]:
    """(trades, added, duplicates): the new file's trades added to the saved ones, without any already saved. Two
    identical lines in one file both count (two fills at the same price); the same file uploaded again adds nothing."""
    have: dict[tuple, int] = {}
    for t in old:
        k = _dedup(t)
        have[k] = have.get(k, 0) + 1
    out, added, dup = list(old), 0, 0
    for t in new:
        k = _dedup(t)
        if have.get(k, 0) > 0:
            have[k] -= 1
            dup += 1
            continue
        out.append(t)
        added += 1
    return out, added, dup


def _key(uid: str) -> str:
    return f"{KEY}{uid}"


def _chunk_ok(c) -> bool:
    """A stored F&O, commodity or currency total that is whole: its segment, year, dates and numbers."""
    if not isinstance(c, dict) or c.get("seg") not in SEGMENTS or not isinstance(c.get("fy"), int) or not 2000 <= c["fy"] <= 2100:
        return False
    if not all(isinstance(c.get(k), str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[k]) for k in ("first", "last")):
        return False
    return all(isinstance(c.get(k), (int, float)) and not isinstance(c.get(k), bool) and math.isfinite(c[k])
               for k in ("pnl", "turnover", "turnover_contract", "charges", "stt", "trades"))


def load(uid: str) -> dict:
    """{"trades": [...], "files": [{name, broker, kind, trades, at}], "fmv": {symbol: price}, "business": [segment-year
    totals], "updated_at"}."""
    got = db.json_value(db.get_setting(_key(uid)), {})
    got = got if isinstance(got, dict) else {}
    ok = []
    for t in got.get("trades") or []:
        if (isinstance(t, dict) and t.get("side") in ("B", "S") and isinstance(t.get("qty"), (int, float)) and t["qty"] > 0
                and isinstance(t.get("price"), (int, float)) and t["price"] >= 0 and isinstance(t.get("d"), str)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", t["d"])):
            ok.append(t)
    fmv = got.get("fmv") if isinstance(got.get("fmv"), dict) else {}
    return {"trades": ok, "files": [f for f in got.get("files") or [] if isinstance(f, dict)],
            "fmv": {k: v for k, v in fmv.items() if isinstance(v, (int, float)) and v > 0},
            "business": [c for c in got.get("business") or [] if _chunk_ok(c)], "updated_at": got.get("updated_at")}


def save(uid: str, trades: list[dict], files: list[dict], fmv: dict | None = None, business: list[dict] | None = None):
    keep = ("d", "t", "side", "qty", "price", "charges", "isin", "symbol", "name", "sym", "exchange", "tid", "fmv", "src", "stt", "bk")
    slim = [{k: t[k] for k in keep if t.get(k) not in (None, "")} for t in trades[:MAX_TRADES]]
    db.set_setting(_key(uid), json.dumps({"trades": slim, "files": files[-MAX_FILES:], "fmv": fmv or {},
                                          "business": (business or [])[-MAX_BUSINESS:],
                                          "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, separators=(",", ":")))


def merge_business(old: list[dict], new: list[dict]) -> tuple[list[dict], int, int, int, list[dict]]:
    """(totals, added, replaced, same, overlaps): a new file's F&O, commodity and currency totals beside the saved
    ones. Lines aren't kept, so a file can't be matched line by line: a segment's year from a file whose dates cover a
    saved one's replaces it (a full year after a quarter), one inside a saved range is already counted, and one that
    doesn't overlap is added (the next quarter). One that overlaps a saved range only in part is left out, the saved
    one kept, and listed in `overlaps` ({name, reason}, as the import's skipped files) with the dates.

    All of this only within one source (`src`: the broker, or the file when it doesn't say): a second broker's file
    for the same year is always added. A total saved before sources were kept (no `src`) matches any."""
    out = list(old)
    added = replaced = same = 0
    overlaps = []
    for c in new:
        hits = [o for o in out if o["seg"] == c["seg"] and o["fy"] == c["fy"] and _same_source(o, c)
                and not (c["last"] < o["first"] or c["first"] > o["last"])]
        if any(_same(o, c) for o in hits) or (hits and any(o["first"] <= c["first"] and c["last"] <= o["last"] for o in hits)):
            same += 1                  # the same file again, or one inside a saved range (a quarter after the year)
            continue
        part = [o for o in hits if not (c["first"] <= o["first"] and o["last"] <= c["last"])]
        if part:
            o = part[0]
            overlaps.append({"name": f"{SEGMENT_NAMES[c['seg']]} {fy_label(c['fy'])}",
                             "reason": f"This file's {_dmy(c['first'])} to {_dmy(c['last'])} overlaps {_dmy(max(c['first'], o['first']))} to "
                                       f"{_dmy(min(c['last'], o['last']))} of a file already uploaded ({_dmy(o['first'])} to {_dmy(o['last'])}), "
                                       f"so it isn't added and the earlier figures are kept. Upload one file for the whole "
                                       f"period, or start again with this file."})
            continue
        out = [o for o in out if not any(o is h for h in hits)]
        out.append(c)
        if hits:
            replaced += 1
        else:
            added += 1
    return out, added, replaced, same, overlaps


def _dmy(d: str) -> str:
    """2025-09-01 -> 1 Sep 2025."""
    return _date(d).strftime("%-d %b %Y")


def _same_source(a: dict, b: dict) -> bool:
    return not a.get("src") or not b.get("src") or a["src"] == b["src"]


def _same(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in ("seg", "fy", "first", "last", "trades", "pnl", "charges"))


def business_year(fy: int, chunks: list[dict]) -> dict:
    """One year's F&O, commodity and currency totals, by segment: the result before and after charges, turnover and
    the biggest underlyings."""
    segs = []
    for seg in SEGMENTS:
        cs = [c for c in chunks if c["seg"] == seg and c["fy"] == fy]
        if not cs:
            continue
        by: dict[str, dict] = {}
        for c in cs:
            for b in c.get("by") or []:
                if isinstance(b, dict) and isinstance(b.get("pnl"), (int, float)):
                    cur = by.setdefault(str(b.get("u") or "?")[:20], {"pnl": 0.0, "turnover": 0.0, "trades": 0})
                    cur["pnl"] += b["pnl"]
                    cur["turnover"] += b.get("turnover") or 0
                    cur["trades"] += int(b.get("trades") or 0)
        pnl, charges = sum(c["pnl"] for c in cs), sum(c["charges"] for c in cs)
        segs.append({"seg": seg, "label": SEGMENT_NAMES[seg], "trades": int(sum(c["trades"] for c in cs)), "pnl": _r(pnl),
                     "charges": _r(charges), "stt": _r(sum(c["stt"] for c in cs)), "net": _r(pnl - charges),
                     "turnover": _r(sum(c["turnover"] for c in cs)), "turnover_contract": _r(sum(c["turnover_contract"] for c in cs)),
                     "first": min(c["first"] for c in cs), "last": max(c["last"] for c in cs),
                     "options": {k: _r(sum((c.get("options") or {}).get(k) or 0 for c in cs)) for k in ("pnl", "turnover", "trades")},
                     "futures": {k: _r(sum((c.get("futures") or {}).get(k) or 0 for c in cs)) for k in ("pnl", "turnover", "trades")},
                     "by": sorted(({"u": u, **{k: _r(v) for k, v in x.items()}} for u, x in by.items()),
                                  key=lambda x: (x["u"] == "Others", -abs(x["pnl"])))[:30]})
    return {"segments": segs, "pnl": _r(sum(x["pnl"] for x in segs)), "charges": _r(sum(x["charges"] for x in segs)),
            "net": _r(sum(x["net"] for x in segs)), "turnover": _r(sum(x["turnover"] for x in segs)),
            "turnover_contract": _r(sum(x["turnover_contract"] for x in segs)), "trades": sum(x["trades"] for x in segs)}


def with_total(y: dict, business: list[dict], inputs: dict | None, dividends: float = 0.0, units: dict | None = None,
               brought: list[dict] | None = None) -> dict:
    """A year from year() with its F&O totals, the total tax estimate on the user's inputs (and the other regime's
    figure on the same inputs, as a fact), and the return and audit facts. `dividends`: the year's dividend income
    the user included (from Tax tools). `units` is the year's gold, silver, international and debt ETFs and gold bonds
    (instrument_kinds.other_year), shown as their own rows; their gains are already in y's buckets (year() with
    `units`). `brought`: earlier years' intraday and business losses still carried (tax_total.estimate)."""
    biz = business_year(y["fy"], business)
    v = tax_total.clean(inputs) if inputs else tax_total.default_inputs()
    total = tax_total.estimate(y["fy"], v, y["buckets"], y["intraday"]["pnl"], biz["net"], dividends=dividends, brought=brought)
    other = tax_total.estimate(y["fy"], {**v, "regime": "old" if v["regime"] == "new" else "new"}, y["buckets"],
                               y["intraday"]["pnl"], biz["net"], dividends=dividends, brought=brought)
    turnover = (y["intraday"].get("turnover") or 0) + biz["turnover"]
    return {**y, "business": biz, "total": total, "inputs": {**v, "saved": bool(inputs)}, "units": units,
            # its steps too: Money home's bars that climb to the tax follow the regime picked at the top
            "other_regime": {k: other.get(k) for k in ("regime", "total", "slab_tax", "special_tax", "rebate", "surcharge", "surcharge_rate", "cess")} if other.get("available") else None,
            "filing": tax_total.filing_facts(y["fy"], turnover, bool(biz["segments"]) or y["intraday"]["count"] > 0),
            "audit": tax_total.audit_fact(y["fy"], turnover, bool(biz["segments"]) or y["intraday"]["count"] > 0),
            "turnover": _r(turnover)}


CF_YEARS = {"st": 8, "lt": 8, "speculative": 4, "business": 8}       # years a loss can be carried forward


def _carried(fy: int, y: dict, rest: list[dict]) -> list[dict]:
    """The losses still carried after year `fy` (a with_total() result): those brought in and not used, then its own.
    `rest`: the intraday and business losses brought in, which pass through a year with no estimate."""
    t = y["total"]
    bf = y["brought_forward"] + (t["brought_forward"] if t.get("available") else rest)
    out = [{"fy": p["fy"], "kind": p["kind"], "amt": p.get("left", p["amt"]), **({"filed": p["filed"]} if p.get("filed") is not None else {})} for p in bf]
    own = t["carry_forward"] if t.get("available") else {"speculative": max(0.0, -y["intraday"]["pnl"]), "business": max(0.0, -y["business"]["net"])}
    out += [{"fy": fy, "kind": k, "amt": y["carry_forward"][k]} for k in ("st", "lt")]
    out += [{"fy": fy, "kind": k, "amt": own[k]} for k in ("speculative", "business")]
    return [p for p in out if p["amt"] > EPS]


def years_with_total(fys, equity: list[dict], intraday: list[dict], unit_rows: list[dict], units: list[dict], names: dict,
                     business: list[dict], inputs: dict[int, dict], dividends: dict[int, float], limit: int | None = MAX_ROWS,
                     filed: dict[int, list[dict]] | None = None) -> dict[int, dict]:
    """with_total(year()) for each year in `fys`, with the losses carried forward from every earlier year in the files
    (capital losses 8 years, intraday 4 years, business 8 years), oldest first. Assumes each return was filed in time.

    `filed` (tax106): the losses a filed return the user confirmed carries into the next year, by the return's year
    ({fy: [{fy, kind, amt}]}, tax_filed.pools). From the first year after a return, its losses stand in place of all
    those the files carried from that year and before, so none counts twice: the return is what was filed."""
    data = {r["fy"] for r in equity} | {r["fy"] for r in unit_rows} | {i["fy"] for i in intraday} | {b["fy"] for b in business}
    pools: list[dict] = []
    out = {}
    prev = None
    for fy in sorted(set(fys) | {d for d in data if d < max(fys)}):
        got = [r for r in (filed or {}) if r < fy and (prev is None or r >= prev)]
        prev = fy
        source = None
        if got:
            source = max(got)
            pools = [{"fy": p["fy"], "kind": p["kind"], "amt": p["amt"], "filed": source} for p in filed[source] if p["amt"] > EPS]
        live = [p for p in pools if fy - p["fy"] <= CF_YEARS[p["kind"]]]
        cap, rest = [p for p in live if p["kind"] in ("st", "lt")], [p for p in live if p["kind"] not in ("st", "lt")]
        y = with_total(year(fy, equity, intraday, limit if fy in fys else 0, units=unit_rows, brought=cap), business, inputs.get(fy),
                       dividends.get(fy, 0.0), instrument_kinds.other_year(fy, units, names) if fy in fys else None, brought=rest)
        pools = _carried(fy, y, rest)
        if fy in fys:
            if source is not None or any(p.get("filed") is not None for p in live):
                r = source if source is not None else max(p["filed"] for p in live if p.get("filed") is not None)
                y["filed_return"] = {"fy": r, "label": fy_label(r), "applied_here": source is not None}
            out[fy] = y
    return out


def delete(uid: str):
    db.delete_setting(_key(uid))


# ---------- matching buys to sales ----------
def _bonus(lots: list[Lot], a: dict) -> Lot | None:
    """The new lot a bonus issue adds: n shares for every h held before the ex-date, costing nothing. Whole shares
    only, as the company pays fractions in cash."""
    n, h = a["ratio"]
    held = sum(l["qty"] for l in lots if l["src"] != "pnl" and l["d"] < a["ex_date"])
    extra = held * n / h
    if abs(held - round(held)) < EPS:
        extra = math.floor(extra + 1e-9)
    if extra <= EPS:
        return None
    return Lot(d=a["ex_date"], qty=extra, cost=0.0, fmv=None, src="trades", bonus=True)


def _apply(lots: list[Lot], a: dict):
    """A bonus or split on the open lots. Lots from a tax P&L file are left alone: the broker has already counted it."""
    if a.get("kind") == "bonus" and a.get("ratio") and len(a["ratio"]) == 2 and all(isinstance(x, (int, float)) and x > 0 for x in a["ratio"]):
        new = _bonus(lots, a)
        if new:
            lots.append(new)
        return
    f = a.get("factor")
    if not isinstance(f, (int, float)) or not math.isfinite(f) or f <= 0:
        return
    for l in lots:
        if l["src"] != "pnl" and l["d"] < a["ex_date"]:
            l["qty"] = round(l["qty"] * f, 6)


def _pairs(trades: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict]]:
    """(pairs, the rest): a tax P&L line is a sale with its own buy (their ids end ":b" and ":s"), so the two are kept
    together rather than matched first in, first out against other files' lots."""
    groups: dict[str, dict[str, list[dict]]] = {}
    rest: list[dict] = []
    for t in trades:
        tid = str(t.get("tid") or "")
        if t.get("src") == "pnl" and tid.startswith("pnl:") and tid[-2:] in (":b", ":s"):
            groups.setdefault(tid[:-2], {"B": [], "S": []})[t["side"]].append(t)
        else:
            rest.append(t)
    pairs = []
    for g in groups.values():
        n = min(len(g["B"]), len(g["S"]))
        pairs += list(zip(g["B"][:n], g["S"][:n]))
        rest += g["B"][n:] + g["S"][n:]      # half a line (an edited file): matched the usual way
    return pairs, rest


def _counted(actions: list[dict]) -> list[tuple[str, float, bool]]:
    """(ex-date, shares after a share before, whether it's a bonus that adds its own lot) for each bonus or split, once
    a day and kind, as _one applies them."""
    out, seen = [], set()
    for a in actions or []:
        ex = a.get("ex_date") or ""
        if not ex or (ex, a.get("kind")) in seen:
            continue
        r = a.get("ratio")
        if a.get("kind") == "bonus" and r and len(r) == 2 and all(isinstance(x, (int, float)) and x > 0 for x in r):
            seen.add((ex, a.get("kind")))
            out.append((ex, (r[0] + r[1]) / r[1], True))
            continue
        f = a.get("factor")
        if isinstance(f, (int, float)) and math.isfinite(f) and f > 0:
            seen.add((ex, a.get("kind")))
            out.append((ex, float(f), False))
    return out


def _covered(pairs: list[tuple[dict, dict]], rest: list[dict], actions: list[dict] | None = None) -> tuple[list[tuple[dict, dict]], list[dict]]:
    """(pairs, rest) with a sale that is in both a tradebook and a tax P&L file counted once, as journal.covered does
    for the journal. A P&L line whose sale and buy the tradebook both has on those days is dropped, and the
    tradebook's fills, with their times, are matched the usual way; the line's 31 Jan 2018 value, and its charges and
    STT, go to that day's tradebook fills that have none. Otherwise the line stays as the broker matched it, and the
    tradebook's sale or buy of it on those days is taken out, so neither is counted twice and a buy sold only in the
    P&L file isn't left open.

    A P&L line counts its shares as they were on the sale day; a tradebook buy before a split (`actions`) counts them
    as they were bought, so the buy's shares are scaled by the splits in between. A P&L line for the shares a bonus
    issue added (bought on its ex-date) has no tradebook buy: when the tradebook has the sale, it is the bonus lot
    the tradebook's own shares get, and is dropped too."""
    left: dict[tuple, float] = {}           # (side, day): tradebook shares not yet claimed by a P&L line
    for t in rest:
        if t.get("src") != "pnl":
            left[(t["side"], t["d"])] = left.get((t["side"], t["d"]), 0.0) + t["qty"]
    acts = _counted(actions or [])
    first_buy = min((d for side, d in left if side == "B"), default=None)
    bonus_days = {ex for ex, _, bonus in acts if bonus and first_buy is not None and first_buy < ex}
    keep, take, carry = [], {}, {}
    for b, s in pairs:
        q = min(b["qty"], s["qty"])
        sk, bk = ("S", s["d"]), ("B", b["d"])
        f = 1.0                              # tradebook shares bought that day -> shares on the sale day
        for ex, k, bonus in acts:
            if not bonus and b["d"] < ex <= s["d"]:
                f *= k
        sale_ok = left.get(sk, 0.0) >= q - EPS
        if sale_ok and left.get(bk, 0.0) * f >= q - EPS:
            left[sk] -= q
            left[bk] -= q / f
            _carry(carry, b, s, q, f, bk, sk)
            continue
        if sale_ok and b["d"] in bonus_days and b["d"] < s["d"]:
            left[sk] -= q                    # the bonus lot the tradebook's earlier buys get
            _carry(carry, None, s, q, f, bk, sk)
            continue
        keep.append((b, s))
        for k, n in ((sk, min(q, left.get(sk, 0.0))), (bk, min(q / f, left.get(bk, 0.0)))):
            if n > EPS:
                left[k] -= n
                take[k] = take.get(k, 0.0) + n
    if not take and not carry:
        return keep, rest
    out = []
    for t in rest:
        k = (t["side"], t["d"])
        n = min(take.get(k, 0.0), t["qty"]) if t.get("src") != "pnl" else 0.0
        if n > EPS:
            take[k] -= n
            if t["qty"] - n <= EPS:
                continue
            f = (t["qty"] - n) / t["qty"]
            t = {**t, "qty": t["qty"] - n, **{x: t[x] * f for x in ("charges", "stt") if isinstance(t.get(x), (int, float))}}
        out.append(t)
    return keep, _give(out, carry) if carry else out


def _carry(carry: dict, b: dict | None, s: dict, q: float, f: float, bk: tuple, sk: tuple):
    """What a dropped P&L line knows that the tradebook may not: the 31 Jan 2018 value of a tradebook share bought
    that day (the line's value a share, in the shares of the sale day), and its share of the line's charges and STT."""
    for t, k in ((b, bk), (s, sk)):
        if t is None:
            continue
        c = carry.setdefault(k, {"fmv": None, "charges": 0.0, "stt": None})
        if t["side"] == "B" and t.get("fmv") and c["fmv"] is None:
            c["fmv"] = t["fmv"] * f
        if t.get("charges"):
            c["charges"] += t["charges"] * q / t["qty"]
        if isinstance(t.get("stt"), (int, float)):
            c["stt"] = (c["stt"] or 0.0) + t["stt"] * q / t["qty"]


def _give(rows: list[dict], carry: dict) -> list[dict]:
    """The tradebook fills with what the dropped P&L lines carried (_carry): the value on buys that have none, and
    charges or STT spread by shares over a day's fills when none of them has any."""
    day: dict[tuple, dict] = {}
    for t in rows:
        k = (t["side"], t["d"])
        if k in carry and t.get("src") != "pnl":
            g = day.setdefault(k, {"qty": 0.0, "charges": False, "stt": False})
            g["qty"] += t["qty"]
            g["charges"] = g["charges"] or bool(t.get("charges"))
            g["stt"] = g["stt"] or t.get("stt") is not None
    out = []
    for t in rows:
        k = (t["side"], t["d"])
        g = day.get(k) if t.get("src") != "pnl" else None
        if g and g["qty"] > EPS:
            c, add = carry[k], {}
            if t["side"] == "B" and not t.get("fmv") and c["fmv"]:
                add["fmv"] = c["fmv"]
            if not g["charges"] and c["charges"] > EPS:
                add["charges"] = c["charges"] * t["qty"] / g["qty"]
            if not g["stt"] and c["stt"] is not None:
                add["stt"] = c["stt"] * t["qty"] / g["qty"]
            if add:
                t = {**t, **add}
        out.append(t)
    return out


def fmv_in_files(trades: list[dict], actions: dict[str, list[dict]] | None = None) -> set[str]:
    """The companies whose buys on or before 31 Jan 2018 all have that day's value from a file, as compute() counts
    them: a tradebook buy also has a tax P&L line's value for the same day when the line is counted by the tradebook."""
    by: dict[str, list[dict]] = {}
    for t in trades:
        by.setdefault(lot_key(t), []).append(t)
    out = set()
    for k, ts in by.items():
        if not any(t["side"] == "B" and t["d"] <= GF_DATE for t in ts):
            continue
        pairs, rest = _covered(*_pairs(ts), (actions or {}).get(k) or [])
        if all(t.get("fmv") for t in [b for b, _ in pairs] + rest if t["side"] == "B" and t["d"] <= GF_DATE):
            out.add(k)
    return out


def _intraday_stt(sells: list[dict], frac: float) -> tuple[float, bool]:
    """(STT to deduct, whether it's an estimate) on `frac` of these sales: the file's figure, else the intraday rate on
    the sale value. Capital gains never use it."""
    stt, est = 0.0, False
    for t in sells:
        if t.get("stt") is None:
            stt, est = stt + IN_EQUITY_MIS["stt_sell"] * t["qty"] * t["price"], True
        else:
            stt += t["stt"]
    return stt * frac, est


def _round_trip(key: str, d: str, qty: float, buy_gross: float, sell_gross: float, buy: float, sell: float, stt: float, est: bool) -> dict:
    """One intraday round trip (RC3M-011). `buy` and `sell` are with the charges (and the STT on the sale), so `pnl` is the
    profit the return taxes: speculative business income is worked out after the expenses (brokerage, STT, section
    36(1)(xv)). `diff` and `turnover` are the difference between the sale and the purchase before any expense and its
    absolute value: the ICAI Guidance Note on Tax Audit counts a speculative transaction's turnover as the aggregate of
    these differences."""
    diff = sell_gross - buy_gross
    return {"key": key, "d": d, "fy": fy_of(d), "qty": qty, "buy": buy, "sell": sell, "pnl": sell - buy, "diff": diff,
            "turnover": abs(diff), "stt": stt, "stt_est": est}


def _pair(key: str, buy: dict, sale: dict, fmv: float | None, out: dict):
    """One tax P&L line: intraday when bought and sold the same day, else a realised gain as the broker matched it,
    grandfathered like any other lot."""
    q = min(buy["qty"], sale["qty"])
    cost = q * buy["price"] + (buy.get("charges") or 0) * q / buy["qty"]
    gross = q * sale["price"]
    net = gross - (sale.get("charges") or 0) * q / sale["qty"]
    d, bd = sale["d"], buy["d"]
    if d == bd:
        stt, est = _intraday_stt([sale], q / sale["qty"])
        net -= stt
        out["intraday"].append(_round_trip(key, d, q, q * buy["price"], gross, cost, net, stt, est))
        return
    lt = long_term(bd, d)
    gf, actual, fmv_total = None, cost, None
    if lt and bd <= GF_DATE and d >= LTCG_START:
        each = buy.get("fmv") or fmv
        if each:
            gf, fmv_total = "applied", each * q
            cost = max(cost, min(each * q, gross))
        else:
            gf = "missing"
    out["realised"].append({"key": key, "bought": bd, "sold": d, "fy": fy_of(d), "qty": q, "cost": cost, "sale": net,
                            "gain": net - cost, "term": "LT" if lt else "ST", "bonus": False, "gf": gf,
                            "actual_cost": actual, "fmv_total": fmv_total, "sale_gross": gross})


def _one(key: str, trades: list[dict], actions: list[dict], fmv: float | None, today: str, out: dict):
    """Every buy and sale of one company, in date order, with its bonuses and splits in between."""
    if not trades:
        return
    days: dict[str, list[dict]] = {}
    for t in trades:
        days.setdefault(t["d"], []).append(t)
    first = min(days)
    events = [(d, 2, d) for d in days]
    seen = set()
    for a in actions:
        ex = a.get("ex_date") or ""
        if first < ex <= today and (ex, a.get("kind")) not in seen:
            seen.add((ex, a.get("kind")))
            events.append((ex, 0, a))
    if first <= GF_DATE:
        events.append((GF_DATE, 3, None))   # at that day's close: after its trades, before anything on 1 Feb
    events.sort(key=lambda e: (e[0], e[1]))
    lots: list[Lot] = []
    for d, kind, payload in events:
        if kind == 0:
            _apply(lots, payload)
            continue
        if kind == 3:                       # grandfathering: each lot held now is valued at the 31 Jan 2018 price
            for l in lots:
                if l["fmv"] is None and fmv:
                    l["fmv"] = fmv * l["qty"]
            continue
        _day(key, d, days[d], lots, out)
    for l in lots:
        if l["qty"] > EPS:
            out["open"].append({"key": key, **l})


def _day(key: str, d: str, trades: list[dict], lots: list[Lot], out: dict):
    """One day's trades in one company: what was bought and sold the same day is intraday; the rest opens a lot or
    is matched to the oldest lots. With every trade's time known, the day goes in time order (_timed)."""
    buys = [t for t in trades if t["side"] == "B"]
    sells = [t for t in trades if t["side"] == "S"]
    clocks = [_clock(t.get("t")) for t in trades]
    if buys and sells and all(clocks):
        _timed(key, d, [t for _, t in sorted(zip(clocks, trades), key=lambda x: (x[0], x[1]["side"] == "S"))], lots, out)
        return
    bq, sq = sum(t["qty"] for t in buys), sum(t["qty"] for t in sells)
    bval, sval = sum(t["qty"] * t["price"] for t in buys), sum(t["qty"] * t["price"] for t in sells)
    bchg, schg = sum(t.get("charges") or 0 for t in buys), sum(t.get("charges") or 0 for t in sells)
    intra = min(bq, sq)
    if intra > EPS:
        buy = intra * bval / bq + bchg * intra / bq
        stt, est = _intraday_stt(sells, intra / sq)
        sell = intra * sval / sq - schg * intra / sq - stt
        out["intraday"].append(_round_trip(key, d, intra, intra * bval / bq, intra * sval / sq, buy, sell, stt, est))
    if bq - intra > EPS:
        q = bq - intra
        fmvs = [t["fmv"] * t["qty"] for t in buys if t.get("fmv")]
        out_fmv = sum(fmvs) / bq * q if fmvs and len(fmvs) == len(buys) else None
        src = "trades" if any(t.get("src") != "pnl" for t in buys) else "pnl"
        lots.append(Lot(d=d, qty=q, cost=q * bval / bq + bchg * q / bq, fmv=out_fmv, src=src, bonus=False))
    left = sq - intra
    if left <= EPS:
        return
    each, chg_each = sval / sq, schg / sq
    left = _sell(key, d, lots, left, each, chg_each, out)
    if left > EPS:
        out["unmatched"].append({"key": key, "d": d, "qty": left, "sale": left * (each - chg_each)})


def _clock(t) -> str | None:
    """A trade's time as HH:MM:SS ("09:15:02", "9:15 AM", "2024-05-01 14:30"), or None when it has none. A time with a
    zone ("2024-05-01T04:30:00Z", "...+05:30") is India time, as the rest of the day's fills."""
    m = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(?:([AP])\.?M\b\.?|(Z|([+-])(\d{2}):?(\d{2}))(?![\d:]))?",
                  str(t or ""), re.I)
    if not m:
        return None
    h, mi, sec = int(m[1]), int(m[2]), int(m[3] or 0)
    if m[4]:
        h = h % 12 + (12 if m[4].upper() == "P" else 0)
    if not (h < 24 and mi < 60 and sec < 60):
        return None
    if m[5]:
        off = 0 if m[5].upper() == "Z" else (1 if m[6] == "+" else -1) * (int(m[7]) * 60 + int(m[8]))
        h, mi = divmod((h * 60 + mi - off + 330) % 1440, 60)
    return f"{h:02d}:{mi:02d}:{sec:02d}"


def _timed(key: str, d: str, trades: list[dict], lots: list[Lot], out: dict):
    """One day's trades, in time order (a buy before a sale at the same time, so the pair is intraday): a sale is
    intraday only against the same day's earlier buys. A sale before them is matched to the oldest lots, and only what
    the lots don't cover is a short sale, intraday against the day's later buys. What is bought and not sold that day
    opens a lot."""
    held: list[list] = []                  # [shares, the buy]: the day's buys not yet sold
    short: list[list] = []                 # [shares, the sale]: the day's sales not yet bought back
    for t in trades:
        q = t["qty"]
        opp = short if t["side"] == "B" else held
        while q > EPS and opp:
            n = min(q, opp[0][0])
            b, s = (t, opp[0][1]) if t["side"] == "B" else (opp[0][1], t)
            buy = n * b["price"] + (b.get("charges") or 0) * n / b["qty"]
            stt, est = _intraday_stt([s], n / s["qty"])
            sell = n * s["price"] - (s.get("charges") or 0) * n / s["qty"] - stt
            out["intraday"].append(_round_trip(key, d, n, n * b["price"], n * s["price"], buy, sell, stt, est))
            q -= n
            opp[0][0] -= n
            if opp[0][0] <= EPS:
                opp.pop(0)
        if q <= EPS:
            continue
        if t["side"] == "B":
            held.append([q, t])
            continue
        q = _sell(key, d, lots, q, t["price"], (t.get("charges") or 0) / t["qty"], out)
        if q > EPS:
            short.append([q, t])
    if held:
        q = sum(n for n, _ in held)
        fmv = sum(t["fmv"] * n for n, t in held) if all(t.get("fmv") for _, t in held) else None
        lots.append(Lot(d=d, qty=q, cost=sum(n * t["price"] + (t.get("charges") or 0) * n / t["qty"] for n, t in held), fmv=fmv,
                        src="trades" if any(t.get("src") != "pnl" for _, t in held) else "pnl", bonus=False))
    for n, t in short:
        out["unmatched"].append({"key": key, "d": d, "qty": n, "sale": n * (t["price"] - (t.get("charges") or 0) / t["qty"])})


def _sell(key: str, d: str, lots: list[Lot], left: float, each: float, chg_each: float, out: dict) -> float:
    """`left` shares sold on day `d` at `each` (less `chg_each` charges a share), matched to the oldest lots. Returns
    the shares no lot covered."""
    while left > EPS and lots:
        l = lots[0]
        q = min(l["qty"], left)
        frac = q / l["qty"]
        cost, f = l["cost"] * frac, (l["fmv"] * frac if l["fmv"] is not None else None)
        l["qty"] -= q
        l["cost"] -= cost
        if l["fmv"] is not None:
            l["fmv"] -= f
        if l["qty"] <= EPS:
            lots.pop(0)
        left -= q
        gross, net = q * each, q * (each - chg_each)
        lt = long_term(l["d"], d)
        gf, actual = None, cost
        if lt and l["d"] <= GF_DATE and d >= LTCG_START:
            if f is not None:
                gf = "applied"
                cost = max(cost, min(f, gross))
            else:
                gf = "missing"
        out["realised"].append({"key": key, "bought": l["d"], "sold": d, "fy": fy_of(d), "qty": q, "cost": cost, "sale": net,
                                "gain": net - cost, "term": "LT" if lt else "ST", "bonus": l.get("bonus", False), "gf": gf,
                                "actual_cost": actual, "fmv_total": f if gf == "applied" else None, "sale_gross": gross})
    return left


def compute(trades: list[dict], actions: dict[str, list[dict]] | None = None, fmv: dict[str, float] | None = None,
            today: str | None = None) -> dict:
    """{"realised", "intraday", "open", "unmatched", "names"} for every company in the trades. `actions` are each
    company's bonuses and splits (by its key), `fmv` its 31 Jan 2018 price a share."""
    today = today or date.today().isoformat()
    by: dict[str, list[dict]] = {}
    names: dict[str, dict] = {}
    for t in trades:
        k = lot_key(t)
        by.setdefault(k, []).append(t)
        n = names.setdefault(k, {"symbol": t.get("sym") or t.get("symbol") or t.get("isin") or k, "name": t.get("name") or "",
                                 "isin": t.get("isin") or "", "listed": bool(t.get("sym"))})
        n["name"] = n["name"] or t.get("name") or ""
        n["isin"] = n["isin"] or t.get("isin") or ""
    out = {"realised": [], "intraday": [], "open": [], "unmatched": [], "names": names}
    for k, ts in by.items():
        pairs, rest = _covered(*_pairs(ts), (actions or {}).get(k) or [])
        for b, s in pairs:
            _pair(k, b, s, (fmv or {}).get(k), out)
        rest.sort(key=lambda t: (t["d"], t.get("t") or ""))
        _one(k, rest, (actions or {}).get(k) or [], (fmv or {}).get(k), today, out)
    out["intraday"] = _by_day(out["intraday"])
    return out


def _by_day(rows: list[dict]) -> list[dict]:
    """Intraday results as one line per company and day, however many files and lines they came from."""
    days: dict[tuple, dict] = {}
    for r in rows:
        cur = days.get((r["key"], r["d"]))
        if cur is None:
            days[(r["key"], r["d"])] = dict(r)
        else:
            for f in ("qty", "buy", "sell", "pnl", "stt"):
                cur[f] += r[f]
            cur["stt_est"] = cur["stt_est"] or r["stt_est"]
    return list(days.values())


# ---------- one financial year ----------
BUCKETS = [("st_new", "Short-term, sold from 23 Jul 2024", IN_STCG), ("st_old", "Short-term, sold before 23 Jul 2024", OLD_STCG),
           ("lt_new", "Long-term, sold from 23 Jul 2024", IN_LTCG), ("lt_old", "Long-term, sold before 23 Jul 2024", OLD_LTCG),
           # mutual funds that aren't equity-oriented (money_mf.py): no exemption; slab-rate gains go to slab income
           ("st_slab", "Short-term at your slab rate (debt and other funds)", 0.0),
           ("lt_112", "Long-term, other funds, 12.5% without indexation", 0.125),
           ("lt_112i", "Long-term, other funds, 20% with indexation", 0.20),
           # US and other foreign shares (money_us_tax.py): unlisted in India, so section 112 after 24 months
           ("st_us", "Short-term, foreign shares, at your slab rate", 0.0),
           ("lt_us", "Long-term, foreign shares, 12.5% (section 112)", 0.125),
           ("lt_usi", "Long-term, foreign shares sold before 23 Jul 2024, 20% with indexation", 0.20),
           # gold, silver, international and debt ETFs and gold bonds (instrument_kinds.bucket_rows)
           ("st_unit", "Short-term at your slab rate (ETFs and gold bonds)", 0.0),
           ("lt_unit", "Long-term, ETFs and gold bonds, 12.5% (section 112)", 0.125),
           # sold before 23 Jul 2024, after 36 months (gold bonds: 12): 20% with indexation, or for a gold bond the lower
           # of that and 10% without it (RC3M-007)
           ("lt_uniti", "Long-term, ETFs and gold bonds sold before 23 Jul 2024, 20% with indexation", 0.20),
           ("lt_unit10", "Long-term, gold bonds sold before 23 Jul 2024, 10% without indexation", 0.10)]
SLAB = {"st_slab", "st_us", "st_unit"}
# slab-rate buckets last: whether they pay more than 20% depends on the user's slab (and 87A), not known here
ST_ORDER = ["st_new", "st_old", "st_slab", "st_us", "st_unit"]
# 12.5% buckets with no exemption before lt_new and lt_old, whose first ₹1.25 lakh is exempt anyway
LT_ORDER = ["lt_112i", "lt_usi", "lt_uniti", "lt_112", "lt_us", "lt_unit", "lt_unit10", "lt_new", "lt_old"]


STEP_NAMES = {"st_new": "short-term gains taxed at 20% (sold from 23 Jul 2024)", "st_old": "short-term gains taxed at 15% (sold before 23 Jul 2024)",
              "lt_new": "long-term gains taxed at 12.5% (sold from 23 Jul 2024)", "lt_old": "long-term gains taxed at 10% (sold before 23 Jul 2024)",
              "st_slab": "short-term gains taxed at your slab rate (mutual funds)", "lt_112": "long-term fund gains taxed at 12.5% without indexation",
              "lt_112i": "long-term fund gains taxed at 20% with indexation",
              "st_us": "short-term gains on foreign shares taxed at your slab rate",
              "lt_us": "long-term gains on foreign shares taxed at 12.5%",
              "lt_usi": "long-term gains on foreign shares taxed at 20% with indexation",
              "st_unit": "short-term gains on ETFs and gold bonds taxed at your slab rate",
              "lt_unit": "long-term gains on ETFs and gold bonds taxed at 12.5%",
              "lt_uniti": "long-term gains on ETFs and gold bonds taxed at 20% with indexation",
              "lt_unit10": "long-term gains on gold bonds taxed at 10% without indexation"}


FOREIGN = {"st_us", "lt_us", "lt_usi"}
# from FY 2025-26 every sale is after the 23 Jul 2024 change and the forms dropped the split, so the date says nothing
# (DH-005: "Short-term, sold from 23 Jul 2024" for FY 2025-26)
PLAIN_LABELS = {"st_new": "Short-term, section 111A (20%)", "lt_new": "Long-term, section 112A (12.5%)"}
PLAIN_STEPS = {"st_new": "short-term gains taxed at 20%", "lt_new": "long-term gains taxed at 12.5%"}


def _side(rows: list[dict]) -> dict:
    """Gains, losses, net and sale value of some sales."""
    return {"gains": _r(sum(r["gain"] for r in rows if r["gain"] > 0)), "losses": _r(-sum(r["gain"] for r in rows if r["gain"] < 0)),
            "net": _r(sum(r["gain"] for r in rows)), "sales": _r(sum(r["sale"] for r in rows))}


def _bucket(r: dict) -> str | None:
    if r.get("bucket"):                     # a mutual fund sale under the non-equity rules
        return r["bucket"]
    if r["term"] == "LT" and r["sold"] < LTCG_START:
        return None                         # exempt then, gains and losses alike
    return f"{'st' if r['term'] == 'ST' else 'lt'}_{'new' if r['sold'] >= RATE_CHANGE else 'old'}"


def money(v: float) -> str:
    """₹ in the Indian way: ₹1,25,000."""
    neg, v = v < 0, abs(round(v))
    s = str(int(v))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"{'-' if neg else ''}₹{s}"


def year(fy: int, realised: list[dict], intraday: list[dict], limit: int | None = MAX_ROWS,
         units: list[dict] | None = None, brought: list[dict] | None = None) -> dict:
    """One financial year: gains and losses by kind and rate, set-off in the order that leaves the least tax (losses
    against the highest-rate gains first), the exemption, the estimated tax and what is left to carry forward.
    `units` are the ETF and gold bond sales from instrument_kinds.bucket_rows: set off with the rest, not listed.
    `brought`: earlier years' capital losses still carried ({fy, kind "st"/"lt", amt}), set off after this year's
    own losses and before the exemption."""
    rows = [r for r in realised if r["fy"] == fy]
    gains = {b: 0.0 for b, _, _ in BUCKETS}
    st_loss = lt_loss = exempt_gain = 0.0
    for r in rows + [u for u in units or [] if u["fy"] == fy]:
        b = _bucket(r)
        if b is None:
            exempt_gain += r["gain"]
        elif r["gain"] >= 0:
            gains[b] += r["gain"]
        elif b.startswith("st"):
            st_loss -= r["gain"]
        else:
            lt_loss -= r["gain"]
    net = dict(gains)
    steps: list[str] = []
    names = {**STEP_NAMES, **(PLAIN_STEPS if fy >= 2025 else {})}

    def use(order: list[str], loss: float, what: str) -> float:
        for b in order:
            take = min(net[b], loss)
            if take > EPS:
                net[b] -= take
                loss -= take
                steps.append(f"{what} of {money(take)} set off against {names[b]}.")
        return loss
    st_left = use(ST_ORDER, st_loss, "Short-term losses")
    lt_left = use(LT_ORDER, lt_loss, "Long-term losses")
    st_left = use(LT_ORDER, st_left, "Short-term losses")
    bf = []
    for p in sorted(brought or [], key=lambda p: (p["fy"], p["kind"])):       # oldest first; long-term before short-term
        src = f" (from your filed return for {fy_label(p['filed'])})" if p.get("filed") is not None else ""
        what = f"Brought forward from {fy_label(p['fy'])}{src}: {'short' if p['kind'] == 'st' else 'long'}-term loss"
        left = use(ST_ORDER + LT_ORDER if p["kind"] == "st" else LT_ORDER, p["amt"], what)
        if left > EPS:
            steps.append(f"{what} of {money(left)} not set off this year, still carried forward.")
        bf.append({"fy": p["fy"], "label": fy_label(p["fy"]), "kind": p["kind"], "amt": _r(p["amt"]), "used": _r(p["amt"] - left), "left": _r(left),
                   **({"filed": p["filed"]} if p.get("filed") is not None else {})})
    cap = exemption(fy)
    ex_left, exempt = cap, {b: 0.0 for b in net}
    for b in ("lt_new", "lt_old"):
        take = min(net[b], ex_left)
        if take > EPS:
            exempt[b] = take
            ex_left -= take
    used = cap - ex_left
    if used > EPS:
        steps.append(f"{money(used)} of long-term gains is exempt (the {money(cap)} a year limit).")
    buckets, tax = [], 0.0
    for b, label, rate in BUCKETS:
        taxable = max(0.0, net[b] - exempt[b])
        t = taxable * rate
        tax += t
        if gains[b] or net[b]:
            buckets.append({"key": b, "label": PLAIN_LABELS.get(b, label) if fy >= 2025 else label, "rate": rate, "gains": _r(gains[b]), "after_setoff": _r(net[b]),
                            "exempt": _r(exempt[b]), "taxable": _r(taxable), "tax": _r(t), **({"slab": True} if b in SLAB else {})})
    if st_left > EPS or lt_left > EPS:
        steps.append(f"Left to carry forward: {money(st_left)} short-term and {money(lt_left)} long-term loss.")
    # the short-term and long-term totals are of Indian shares (and funds); US and other foreign shares, taxed under
    # their own rules, have theirs apart (their tax is in the buckets either way)
    home = [r for r in rows if _bucket(r) not in FOREIGN]
    abroad = [r for r in rows if _bucket(r) in FOREIGN]
    st_rows = [r for r in home if r["term"] == "ST"]
    lt_rows = [r for r in home if r["term"] == "LT" and _bucket(r)]
    intra = [i for i in intraday if i["fy"] == fy]
    rows_out = sorted(rows, key=lambda r: (r["sold"], r["key"]))
    return {
        "fy": fy, "label": fy_label(fy),
        "stcg": _side(st_rows), "ltcg": _side(lt_rows),
        "foreign": {"st": _side([r for r in abroad if r["term"] == "ST"]), "lt": _side([r for r in abroad if r["term"] == "LT"]),
                    "count": len(abroad)} if abroad else None,
        "exempt_old": _r(exempt_gain) if any(_bucket(r) is None for r in rows) else None,
        "exemption": {"limit": cap, "used": _r(used), "left": _r(ex_left)},
        "buckets": buckets, "steps": steps, "tax": _r(tax), "tax_with_cess": _r(tax * (1 + CESS)),
        "carry_forward": {"st": _r(st_left), "lt": _r(lt_left)}, "brought_forward": bf,
        # this year's own capital losses, so the gains table can show them and add up (DH-005)
        "losses": {"st": _r(st_loss), "lt": _r(lt_loss)},
        "intraday": {"count": len(intra), "buy": _r(sum(i["buy"] for i in intra)), "sell": _r(sum(i["sell"] for i in intra)),
                     "pnl": _r(sum(i["pnl"] for i in intra)), "turnover": _r(sum(i["turnover"] for i in intra)),
                     "gross": _r(sum(i["diff"] for i in intra)), "charges": _r(sum(i["diff"] - i["pnl"] for i in intra)),
                     "stt": _r(sum(i["stt"] for i in intra)), "stt_estimated": any(i["stt_est"] for i in intra)},
        "gf_missing": sum(1 for r in rows if r["gf"] == "missing"), "gf_applied": sum(1 for r in rows if r["gf"] == "applied"),
        "count": len(rows), "rows": [_row(r) for r in rows_out[:limit]],
    }


def _r(v, dp=2):
    return None if v is None else round(v, dp)


def _row(r: dict) -> dict:
    return {"key": r["key"], "bought": r["bought"], "sold": r["sold"], "qty": round(r["qty"], 4), "cost": _r(r["cost"]),
            "sale": _r(r["sale"]), "gain": _r(r["gain"]), "term": r["term"], "bonus": r["bonus"], "gf": r["gf"],
            "rate": r["rate"] if "rate" in r else (rates(r["sold"])[0] if r["term"] == "ST" else rates(r["sold"])[1]),
            **({"mf": True, "kind": r.get("kind")} if r.get("src") == "mf" else {})}


# ---------- open lots below cost ----------
def below_cost(open_lots: list[dict], quotes: dict[str, dict], today: str) -> dict:
    """Open lots worth less than they cost at today's price: how much below, how long held, and whether a sale today
    would be short or long term. Facts only."""
    rows, unpriced = [], 0
    for l in open_lots:
        price = (quotes.get(l["key"]) or {}).get("price")
        if not price:
            unpriced += 1
            continue
        value = l["qty"] * price
        diff = value - l["cost"]
        if diff >= -0.005:
            continue
        lt = long_term(l["d"], today)
        rows.append({"key": l["key"], "bought": l["d"], "qty": round(l["qty"], 4), "cost": _r(l["cost"]),
                     "cost_each": _r(l["cost"] / l["qty"]) if l["qty"] else None, "price": _r(price), "value": _r(value),
                     "loss": _r(diff), "loss_pct": _r(diff / l["cost"] * 100, 1) if l["cost"] else None,
                     "days": (_date(today) - _date(l["d"])).days, "term": "LT" if lt else "ST",
                     "long_from": None if lt else long_from(l["d"]), "bonus": l.get("bonus", False)})
    rows.sort(key=lambda r: r["loss"])
    return {"rows": rows, "unpriced": unpriced, "open": len(open_lots),
            "st": _r(sum(r["loss"] for r in rows if r["term"] == "ST")), "lt": _r(sum(r["loss"] for r in rows if r["term"] == "LT"))}


def holdings_check(open_lots: list[dict], items: list[dict]) -> list[dict]:
    """Companies where the shares left open by the trade files differ from My Holdings (a file missing, a transfer
    in, or a bonus not yet in the data)."""
    have: dict[str, float] = {}
    for l in open_lots:
        have[l["key"]] = have.get(l["key"], 0) + l["qty"]
    held = {i["symbol"]: float(i["qty"]) for i in items if i.get("symbol")}
    out = []
    for k in sorted(have):                  # only companies in the files: a holding from another broker isn't a gap
        a, b = round(have[k], 4), round(held.get(k, 0), 4)
        if k in held and abs(a - b) > 1e-3:
            out.append({"key": k, "files": a, "holdings": b})
    return out[:50]


def report(trades: list[dict], actions: dict, fmv: dict, quotes: dict, items: list[dict], today: str,
           business: list[dict] | None = None, inputs: dict[int, dict] | None = None, extra: list[dict] | None = None,
           dividends: dict[int, float] | None = None, more_years: set[int] | None = None, filed: dict[int, list[dict]] | None = None) -> dict:
    """The whole page: every financial year with trades or F&O (and the current one), each with its total tax
    estimate, open lots below cost, and the lines that couldn't be worked out."""
    c = compute(trades, actions, fmv, today)
    c["realised"] += extra or []              # mutual fund sales (money_mf.realised), worked out there
    business, inputs = business or [], inputs or {}
    equity, units = split_units(c)
    fys = sorted({r["fy"] for r in c["realised"]} | {i["fy"] for i in c["intraday"]} | {b["fy"] for b in business} | {fy_of(today), fy_of(today) - 1}      # this year and the one being filed now: every Money page opens on the same year
                 | set(dividends or {}) | set(more_years or ()) | {fy_of(u["d"]) for u in c["unmatched"]},      # Release 225: a sale not counted is in its year too
                 reverse=True)
    unmatched, missed = {}, {}
    for u in c["unmatched"]:
        missed.setdefault(fy_of(u["d"]), []).append(u["key"])
        cur = unmatched.setdefault(u["key"], {"key": u["key"], "qty": 0.0, "first": u["d"]})
        cur["qty"] = round(cur["qty"] + u["qty"], 4)
        cur["first"] = min(cur["first"], u["d"])
    unit_rows = instrument_kinds.bucket_rows(units, c["names"])
    got = years_with_total(fys, equity, c["intraday"], unit_rows, units, c["names"], business, inputs, dividends or {}, filed=filed)
    # Release 225 (P1-9): the sales with no purchase in the files, by year: said beside the year's tax, which leaves them out
    return {"years": [{**got[y], "not_counted": {"sales": len(missed[y]), "keys": sorted(set(missed[y]))[:10]} if y in missed else None} for y in fys],
            "current_fy": fy_of(today), "kinds": kinds(c["names"]), "not_counted": len(c["unmatched"]),
            "unit_notes": instrument_kinds.NOTES if any(kinds(c["names"]).values()) else [],
            "below_cost": below_cost(c["open"], quotes, today), "names": c["names"],
            "unmatched_sales": sorted(unmatched.values(), key=lambda u: u["first"])[:100],
            "holdings_check": holdings_check(c["open"], items) if items else [],
            "pre_2018": sorted({l["key"] for l in c["open"] if l["d"] <= GF_DATE} | {r["key"] for r in c["realised"] if r["gf"]}),
            "rules": SETOFF_RULES, "notes": NOTES, "disclaimer": DISCLAIMER}


# ---------- ETFs, REITs, InvITs and gold bonds (instrument_kinds) ----------
def split_units(c: dict) -> tuple[list[dict], list[dict]]:
    """(sales taxed like shares, the other units' sales) from compute(): REIT and InvIT units sold before 23 Jul 2024
    get their 36-month rule first."""
    instrument_kinds.adjust_trusts(c["realised"], c["names"])
    return instrument_kinds.split(c["realised"], c["names"])


def kinds(names: dict) -> dict[str, str]:
    """The badge for each key that isn't a company's shares ("Gold ETF", "REIT"...)."""
    out = {}
    for k, n in names.items():
        code = instrument_kinds.code_of(n)
        if instrument_kinds.base(code) != "stock":
            out[k] = instrument_kinds.label(code)
    return out
