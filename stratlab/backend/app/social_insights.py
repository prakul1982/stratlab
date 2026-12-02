"""The LinkedIn post's words (social104, owner 2 Dec about the live post "Aerospace and defense in the US: 84 listed companies in 10 layers
(map made 15 Nov 2026) ... Membership check of 27 Nov 2026: 61 of the 85 companies ...": "what is this shit"). A post reads like a sharp
analyst wrote it: a hook first (a surprising true fact or a question), two to four short lines each with a real number, one line pointing
to the theme's free page, a few hashtags, and "Facts, not investment advice." No internal words ("layers", "map made", "membership check").

Every figure comes from one snapshot of stored data (snapshot(): the theme's public page as public_themes.view builds it, plus the stored
heatmap rows, the screens' index, the other market's page of the same theme and the company-to-theme links), each with its date, and the
post uses ONE count of the theme's companies: the companies its public page lists (v["members"]). A subset is always named as one
("70 of the 84 have a market value").

Insight types (TYPES), each skipped when its data is missing, rotated so consecutive posts differ:
  - concentration: how much of the theme's market value the largest few make up;
  - movers: the biggest one-month gain and fall (the heatmap's stored month, with its day), the year so far beside it;
  - profit: how many made a profit in their latest full year, and how many grew revenue over three years (the screens' index);
  - versus: the same theme in India and the US (counts and largest companies; rupees with their dollar figure at the stored rate);
  - spread: largest against smallest, and how many sit in each size band;
  - multi: the company that appears in the most public themes;
  - top: the largest companies (a fallback when nothing else has data).

trace() is the guard: it lists every number in a post (or its image) that doesn't come from the snapshot, and the post is refused when
any does. Pure functions: nothing here reads storage or a network."""
from __future__ import annotations

import re
from datetime import datetime

LIMIT = 1300
NOT_ADVICE = "Facts, not investment advice."
TYPES = ("concentration", "movers", "profit", "spread", "versus", "multi")
FALLBACK = "top"
MIN_COS = 6                      # companies with a figure a type needs before it says anything
COVER = 0.6                      # ...and the share of the theme's companies they must be


# ---------- words ----------
def day_text(iso) -> str:
    s = str(iso or "")[:10]
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        return ""
    return f"{d.day} {d.strftime('%b %Y')}"


_SUFFIX = re.compile(r"(?:,?\s+(?:Inc\.?|Incorporated|Corp\.?|Corporation|Co\.?|Company|Ltd\.?|Limited|PLC|plc|N\.?V\.?|S\.?A\.?|AG|SE|L\.?P\.?|"
                     r"Holdings? Corp\.?|Class [A-C]|/[A-Za-z]{2,4}/?))+\s*$")


def short_name(name: str) -> str:
    """ "Lockheed Martin Corp" -> "Lockheed Martin", "Hindustan Aeronautics Ltd" -> "Hindustan Aeronautics" (a name with nothing left keeps itself)."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()
    out = _SUFFIX.sub("", n).strip(" ,")
    return out or n


def theme_words(label: str) -> str:
    """The theme's name inside a sentence: "aerospace and defense", "IT services" (an acronym keeps its capitals)."""
    t = str(label or "").strip()
    if len(t) > 1 and t[0].isupper() and t[1].islower():
        return t[0].lower() + t[1:]
    return t


# a theme whose name already names its companies ("Private banks", "Electric utilities"): "20 listed Indian private banks", not "... banks companies"
NOUNS = {"banks": "bank", "lenders": "lender", "insurers": "insurer", "airlines": "airline", "utilities": "utility", "homebuilders": "homebuilder",
         "restaurants": "restaurant", "trusts": "trust", "railroads": "railroad", "hospitals": "hospital", "miners": "miner", "reits": "REIT"}
ADJ = {"semiconductors": "semiconductor"}       # ... and one said as a plural noun but used before "companies" in the singular


def things(label: str, plural: bool = True) -> str:
    """The theme's companies in a sentence: "aerospace and defense companies", "private banks", "semiconductor companies"; singular with
    `plural` False: "aerospace and defense company", "private bank"."""
    t = theme_words(label)
    head, _, last = t.rpartition(" ")
    if last.lower() in NOUNS:
        return t if plural else f"{head} {NOUNS[last.lower()]}".strip()
    if last.lower() in ADJ:
        t = f"{head} {ADJ[last.lower()]}".strip()
    return f"{t} {'companies' if plural else 'company'}"


def adj(region: str) -> str:
    return "Indian" if region == "IN" else "US"


def market(region: str) -> str:
    return "India" if region == "IN" else "the US"


def usd_text(v: float) -> str:
    """$ million -> "$4.87T", "$85.8B", "$950M" (stock_pages.usd_text's rule, kept here so this module stays pure)."""
    if round(v / 1e3, 1) >= 1e3:
        return f"${v / 1e6:,.2f}T"
    if round(v) >= 1e3:
        return f"${v / 1e3:,.1f}B"
    return f"${v:,.0f}M" if round(v) >= 1 else "<$1M"


def _inr_group(v: float) -> str:
    s = f"{round(v):d}"
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr_text(v: float) -> str:
    """₹ crore -> "₹7.70 lakh crore", "₹20,345 crore" (stock_pages.inr_text's rule)."""
    if round(v) >= 1e5:
        return f"₹{v / 1e5:,.2f} lakh crore"
    return f"₹{_inr_group(v)} crore" if round(v) >= 1 else "<₹1 crore"


def money(region: str, v: float) -> str:
    return usd_text(v) if region == "US" else inr_text(v)


def crore_to_musd(v: float, fx: float) -> float:
    """₹ crore at `fx` rupees a dollar -> $ million."""
    return v * 10.0 / fx


def pct(v: float) -> str:
    """A share: "55%" (whole percent)."""
    return f"{round(v):d}%"


def move(v: float) -> str:
    """A price change: "+34.2%", "−21.5%"."""
    r = round(v, 1)
    return f"+{r:.1f}%" if r > 0 else (f"−{abs(r):.1f}%" if r < 0 else "0.0%")


def times(v: float) -> str:
    """A ratio said plainly: 3,546 -> "3,500", 47.3 -> "47", 4.26 -> "4.3"."""
    if v >= 1000:
        return f"{round(v, -2):,.0f}"
    if v >= 100:
        return f"{round(v, -1):,.0f}"
    if v >= 10:
        return f"{round(v):,.0f}"
    return f"{v:.1f}"


def n_word(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def names_list(xs: list[str]) -> str:
    if len(xs) <= 1:
        return "".join(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1]


# ---------- the snapshot ----------
def snapshot(v: dict, extra: dict | None = None) -> dict:
    """One theme's figures, each with its date, from its public page's view (public_themes.view) and what social.gather read beside it:
    {"heat": {"day", "m1": {sym: %}, "ytd": {sym: %}}, "fin": {sym: (net margin, 3-year revenue growth)}, "other": the other market's view
    of the same theme, "multi": {sym: public themes it is in}, "themes_total": public themes of the market, "fx": rupees a dollar}."""
    extra = extra or {}
    seen, cos = set(), []
    for layer in v.get("layers") or []:
        for c in layer.get("companies") or []:
            s = c.get("symbol")
            if not s or s in seen:
                continue
            seen.add(s)
            cap = c.get("cap_v") if isinstance(c.get("cap_v"), (int, float)) and c.get("cap_v") > 0 else None
            cos.append({"s": s, "name": short_name(c.get("name") or s), "cap": float(cap) if cap else None, "rev": bool(c.get("revenue"))})
    cos.sort(key=lambda c: (c["cap"] is None, -(c["cap"] or 0), c["name"].lower()))
    region = v.get("region") or "US"
    from .public_themes import short_label
    snap = {"region": region, "label": short_label(v.get("label") or v.get("name") or ""), "slug": v.get("slug"),
            "n": int(v.get("members") or len(cos)), "close": v.get("prices"), "cos": cos, "revenue_any": any(c["rev"] for c in cos)}
    syms = {c["s"] for c in cos}
    heat = extra.get("heat") or {}
    if heat.get("day") and isinstance(heat.get("m1"), dict):
        snap["heat"] = {"day": heat["day"], "m1": {s: float(x) for s, x in heat["m1"].items() if s in syms and isinstance(x, (int, float))},
                        "ytd": {s: float(x) for s, x in (heat.get("ytd") or {}).items() if s in syms and isinstance(x, (int, float))}}
    fin = extra.get("fin") or {}
    if fin:
        snap["fin"] = {s: (fin[s][0], fin[s][1]) for s in syms if s in fin}
    o = extra.get("other")
    if isinstance(o, dict) and o.get("members"):
        osnap = snapshot(o)
        top = next((c for c in osnap["cos"] if c["cap"]), None)
        snap["other"] = {"region": osnap["region"], "label": osnap["label"], "n": osnap["n"], "close": osnap["close"],
                         "top": [c for c in osnap["cos"] if c["cap"]][:3] if top else []}
    if isinstance(extra.get("multi"), dict):
        snap["multi"] = {s: int(k) for s, k in extra["multi"].items() if s in syms and isinstance(k, int)}
        snap["themes_total"] = int(extra.get("themes_total") or 0)
    if isinstance(extra.get("fx"), (int, float)) and 20 < extra["fx"] < 500:
        snap["fx"] = round(float(extra["fx"]), 2)
    return snap


def valued(snap: dict) -> list[dict]:
    return [c for c in snap["cos"] if c["cap"]]


def group(snap: dict, n: int | None = None) -> str:
    """ "84 listed US aerospace and defense companies"."""
    return f"{n if n is not None else snap['n']:,} listed {adj(snap['region'])} {things(snap['label'])}"


def _enough(m: int, snap: dict) -> bool:
    return m >= MIN_COS and m >= COVER * snap["n"]


def of_the(m: int, snap: dict, what: str) -> str:
    """ "the 84" when every company has the figure, else "the 70 with a market value" (a subset said as one)."""
    return f"the {snap['n']:,}" if m >= snap["n"] else f"the {m:,} with {what}"


def mf(snap: dict, v: float) -> str:
    """A value in the theme's market's money; a rupee value with its dollar figure at the stored rate when there is one (the house rule:
    rupees with their dollar figure)."""
    if snap["region"] == "IN" and snap.get("fx"):
        return f"{inr_text(v)} (about {usd_text(crore_to_musd(v, snap['fx']))})"
    return money(snap["region"], v)


def capline(c: dict, snap: dict) -> str:
    """ "GE Aerospace ($348.2B)", "HDFC Bank (₹13.24 lakh crore, about $142.4B)"."""
    if snap["region"] == "IN" and snap.get("fx"):
        return f"{c['name']} ({inr_text(c['cap'])}, about {usd_text(crore_to_musd(c['cap'], snap['fx']))})"
    return f"{c['name']} ({money(snap['region'], c['cap'])})"


def _bands(region: str) -> list[tuple[str, float, float]]:
    if region == "US":                       # $ million
        return [("Over $100B", 1e5, 1e18), ("$10B to $100B", 1e4, 1e5), ("$1B to $10B", 1e3, 1e4), ("Under $1B", 0, 1e3)]
    return [("Over ₹1 lakh crore", 1e5, 1e18), ("₹10,000 crore to ₹1 lakh crore", 1e4, 1e5), ("₹1,000 crore to ₹10,000 crore", 1e3, 1e4),
            ("Under ₹1,000 crore", 0, 1e3)]


BAND_FIGURES = {"$100B", "$10B", "$1B", "₹1 lakh crore", "₹10,000 crore", "₹1,000 crore"}


def _band_counts(snap: dict) -> list[tuple[str, int]]:
    caps = [c["cap"] for c in valued(snap)]
    return [(name, sum(1 for x in caps if lo <= x < hi)) for name, lo, hi in _bands(snap["region"])]


# ---------- the insights ----------
def _card(title: str, sub: str, bars: list[dict], note: str, signed: bool = False, kind: str = "bars") -> dict:
    return {"title": title, "sub": sub, "bars": bars, "note": note, "signed": signed, "kind": kind}


def i_top(snap: dict) -> dict | None:
    vs = valued(snap)
    if len(vs) < 3 or not day_text(snap["close"]):
        return None
    r, close = snap["region"], day_text(snap["close"])
    a = vs[0]
    rest = vs[1:5]
    return {"type": "top",
            "hook": f"{a['name']} is the largest of the {group(snap)}, worth {mf(snap, a['cap'])}.",
            "lines": [f"Next by market value: {', '.join(capline(c, snap) for c in rest[:3])}.",
                      f"Market values at the {close} close."],
            "short": f"Largest at the {close} close: {', '.join(capline(c, snap) for c in vs[:3])}.",
            "card": _card(f"The {min(5, len(vs))} largest {adj(r)} {things(snap['label'])}",
                          f"Market value at the {close} close", [{"label": c["name"], "value": c["cap"], "text": mf(snap, c["cap"])} for c in vs[:5]],
                          _cover_note(snap, len(vs), "a market value"))}


def _cover_note(snap: dict, m: int, what: str) -> str:
    return "" if m >= snap["n"] else f"{m:,} of the {snap['n']:,} companies have {what} in the data."


def i_concentration(snap: dict) -> dict | None:
    vs = valued(snap)
    if not _enough(len(vs), snap) or len(vs) < 8 or not day_text(snap["close"]):
        return None
    r, close = snap["region"], day_text(snap["close"])
    total = sum(c["cap"] for c in vs)
    top3 = sum(c["cap"] for c in vs[:3])
    s3 = 100 * top3 / total
    if s3 < 25:
        return None
    k10 = min(10, len(vs) - 1)
    s10 = 100 * sum(c["cap"] for c in vs[:k10]) / total
    hook = (f"Just 3 of the {group(snap)} make up {pct(s3)} of their combined market value." if s3 >= 40 else
            f"The 3 largest of the {group(snap)} account for {pct(s3)} of their combined market value.")
    lines = [f"{names_list([capline(c, snap) for c in vs[:3]])}: {mf(snap, top3)} of {mf(snap, total)} at the {close} close.",
             f"The {k10} largest make up {pct(s10)}; the other {len(vs) - k10:,}{'' if len(vs) == snap['n'] else ' with a market value'} share the rest."]
    if len(vs) < snap["n"]:
        lines.append(f"{len(vs):,} of the {snap['n']:,} have a market value in the data; the rest are left out of the sums.")
    others = sum(c["cap"] for c in vs[5:])
    bars = [{"label": c["name"], "value": c["cap"], "text": mf(snap, c["cap"])} for c in vs[:5]]
    if len(vs) > 5:
        bars.append({"label": f"The other {len(vs) - 5:,}", "value": others, "text": mf(snap, others), "muted": True})
    return {"type": "concentration", "hook": hook, "lines": lines,
            "short": f"The 3 largest make up {pct(s3)} of the group's market value ({close} close).",
            "card": _card(f"{pct(s3)} of the market value sits in 3 companies", f"{adj(r)} {theme_words(snap['label'])} · market value at the {close} close",
                          bars, _cover_note(snap, len(vs), "a market value")),
            "tags": ["MarketCap"]}


def i_movers(snap: dict) -> dict | None:
    h = snap.get("heat") or {}
    m1 = h.get("m1") or {}
    if not _enough(len(m1), snap) or not day_text(h.get("day")):
        return None
    day = day_text(h["day"])
    names = {c["s"]: c["name"] for c in snap["cos"]}
    order = sorted(m1.items(), key=lambda kv: -kv[1])
    (gs, gv), (ls, lv) = order[0], order[-1]
    if gv <= 0 and lv >= 0:
        return None
    m = len(m1)
    full = m >= snap["n"]
    among = f"the {m:,} {adj(snap['region'])} {things(snap['label'])}" + ("" if full else " with a full month of prices")
    if full:
        among = f"the {group(snap)}"
    up = sum(1 for _, x in order if x > 0)
    if gv > 0:
        hook = f"{names[gs]} rose {move(gv)[1:]} in the month to {day}, the biggest gain of {among}."
    else:
        hook = f"Every one of {among} fell in the month to {day}."
    lines = []
    if lv < 0:
        lines.append(f"Biggest fall: {names[ls]}, {move(lv)}.")
    lines.append(f"{up:,} of the {m:,} ended the month higher.")
    ytd = h.get("ytd") or {}
    if len(ytd) >= MIN_COS:
        ys, yv = max(ytd.items(), key=lambda kv: kv[1])
        lines.append(f"Year to date, {names[ys]} leads the group at {move(yv)}.")
    ups = [kv for kv in order[:3] if kv[1] > 0]
    downs = [kv for kv in reversed(order[-3:]) if kv[1] < 0]
    bars = [{"label": names[s], "value": x, "text": move(x)} for s, x in ups] + [{"label": names[s], "value": x, "text": move(x)} for s, x in reversed(downs)]
    return {"type": "movers", "hook": hook, "lines": lines,
            "short": f"In the month to {day}, {names[gs]} rose the most ({move(gv)}).",
            "card": _card(f"Biggest moves in the month to {day}", f"{adj(snap['region'])} {theme_words(snap['label'])} · price change over one month",
                          bars, _cover_note(snap, len(m1), "a full month of prices"), signed=True),
            "tags": ["StockMarket"]}


def _fin_counts(snap: dict) -> tuple[int, int, int, int]:
    fin = snap.get("fin") or {}
    margins = [m for m, _ in fin.values() if isinstance(m, (int, float))]
    growth = [g for _, g in fin.values() if isinstance(g, (int, float))]
    return sum(1 for m in margins if m > 0), len(margins), sum(1 for g in growth if g > 0), len(growth)


def i_profit(snap: dict) -> dict | None:
    p, mp, g, mg = _fin_counts(snap)
    if not _enough(mp, snap):
        return None
    t = f"{adj(snap['region'])} {theme_words(snap['label'])}"
    if mp >= snap["n"]:
        hook = f"How many of the {group(snap)} make money? {p:,} of {mp:,} made a profit in their latest full year."
    else:
        hook = f"How many of the {group(snap)} make money? {p:,} of the {mp:,} with a reported year made a profit in their latest full year."
    lines = []
    if _enough(mg, snap):
        lines.append(f"All {of_the(mg, snap, 'three years of revenue')[4:]} grew revenue over the last 3 years." if g == mg else
                     f"{g:,} of {of_the(mg, snap, 'three years of revenue')} grew revenue over the last 3 years.")
    fin = snap.get("fin") or {}
    losers = [c for c in valued(snap) if isinstance((fin.get(c["s"]) or (None, None))[0], (int, float)) and fin[c["s"]][0] <= 0]
    if losers:
        lines.append(f"The {mp - p:,} that made a loss include {names_list([c['name'] for c in losers[:2]])}.")
    bars = [{"label": "Made a profit", "value": p, "text": f"{p:,}", "tone": "up"}, {"label": "Made a loss", "value": mp - p, "text": f"{mp - p:,}", "tone": "down"}]
    if _enough(mg, snap):
        bars += [{"label": "Revenue grew (3 years)", "value": g, "text": f"{g:,}", "tone": "up"},
                 {"label": "Revenue shrank (3 years)", "value": mg - g, "text": f"{mg - g:,}", "tone": "down"}]
    return {"type": "profit", "hook": hook, "lines": lines,
            "short": f"{p:,} of {of_the(mp, snap, 'a reported year')} made a profit in their latest full year.",
            "card": _card(f"{p:,} of {mp:,} made a profit", f"{t} · latest full year as each company reported it", bars,
                          _cover_note(snap, mp, "a reported full year"), kind="counts"),
            "tags": ["Earnings"]}


def median(xs: list[float]) -> float:
    ys = sorted(xs)
    k = len(ys) // 2
    return ys[k] if len(ys) % 2 else (ys[k - 1] + ys[k]) / 2


def i_spread(snap: dict) -> dict | None:
    """The largest against the middle company (the median: a lone tiny listing at the bottom doesn't make the story), and how many sit in
    each size band."""
    vs = valued(snap)
    if not _enough(len(vs), snap) or len(vs) < 10 or not day_text(snap["close"]):
        return None
    r, close = snap["region"], day_text(snap["close"])
    big, mid = vs[0], median([c["cap"] for c in vs])
    ratio = big["cap"] / mid
    if ratio < 3:
        return None
    t = f"{adj(r)} {things(snap['label'], plural=False)}"
    bands = _band_counts(snap)
    hi, lo = bands[0], bands[-1]
    lines = [f"Largest: {capline(big, snap)}. Middle of the pack: {mf(snap, mid)}. Values at the {close} close."]
    if hi[1] and lo[1]:
        lines.append(f"{hi[1]:,} {'is' if hi[1] == 1 else 'are'} worth {hi[0][0].lower() + hi[0][1:]}; {lo[1]:,} {lo[0][0].lower() + lo[0][1:]}.")
    if len(vs) < snap["n"]:
        lines.append(f"{len(vs):,} of the {snap['n']:,} have a market value in the data.")
    return {"type": "spread",
            "hook": f"The typical {t} is worth {mf(snap, mid)}. {big['name']} is worth about {times(ratio)} times that.",
            "lines": lines,
            "short": f"{big['name']} is worth about {times(ratio)} times the group's middle company ({close} close).",
            "card": _card(f"Half are worth under {money(r, mid)}", f"{adj(r)} {theme_words(snap['label'])} · companies by market value at the {close} close",
                          [{"label": name, "value": k, "text": f"{k:,}"} for name, k in bands], _cover_note(snap, len(vs), "a market value"), kind="counts"),
            "tags": ["MarketCap"]}


def _versus_rows(snap: dict) -> tuple[dict, dict] | None:
    o = snap.get("other")
    if not o or not o.get("top") or not valued(snap) or not snap.get("fx") or o["n"] < 8:
        return None
    me = {"region": snap["region"], "n": snap["n"], "top": valued(snap)[:3], "close": snap["close"]}
    them = {"region": o["region"], "n": o["n"], "top": o["top"], "close": o["close"]}
    return (me, them) if snap["region"] == "US" else (them, me)


def usd_of(c: dict, region: str, fx: float) -> float:
    return c["cap"] if region == "US" else crore_to_musd(c["cap"], fx)


def both(c: dict, region: str, fx: float) -> str:
    """A company's value in its market's money, a rupee value with its dollar figure: "₹3.10 lakh crore, about $36.6B"."""
    return usd_text(c["cap"]) if region == "US" else f"{inr_text(c['cap'])}, about {usd_text(crore_to_musd(c['cap'], fx))}"


def i_versus(snap: dict) -> dict | None:
    got = _versus_rows(snap)
    if not got or not day_text(got[0]["close"]) or not day_text(got[1]["close"]):
        return None
    us, ind = got
    fx = snap["fx"]
    a, b = us["top"][0], ind["top"][0]
    ua, ub = usd_of(a, "US", fx), usd_of(b, "IN", fx)
    t = things(snap["label"])
    lines = [f"Largest in the US: {a['name']} ({both(a, 'US', fx)}). In India: {b['name']} ({both(b, 'IN', fx)}).",
             (f"{a['name']} alone is worth about {times(ua / ub)} times {b['name']}." if ua >= ub else
              f"{b['name']} is worth about {times(ub / ua)} times {a['name']}.")]
    bars = [{"label": f"{c['name']} (US)", "value": usd_of(c, "US", fx), "text": both(c, "US", fx)} for c in us["top"][:3]]
    bars += [{"label": f"{c['name']} (India)", "value": usd_of(c, "IN", fx), "text": both(c, "IN", fx)} for c in ind["top"][:3]]
    return {"type": "versus",
            "hook": (f"The US has {us['n']:,} listed {t}. India has {ind['n']:,}. Here is how the biggest compare." if snap["region"] == "US" else
                     f"India has {ind['n']:,} listed {t}. The US has {us['n']:,}. Here is how the biggest compare."),
            "lines": lines,
            "short": f"In India, the same theme has {ind['n']:,} listed companies; its largest is {b['name']} ({both(b, 'IN', fx)})."
            if snap["region"] == "US" else f"In the US, the same theme has {us['n']:,} listed companies; its largest is {a['name']} ({both(a, 'US', fx)}).",
            "card": _card(f"{snap['label']}: the US and India", f"Market value, US at the {day_text(us['close'])} close, India at the {day_text(ind['close'])} close",
                          bars, f"Rupees at ₹{fx:,.2f} to the dollar."),
            "tags": ["IndiaVsUS", "GlobalMarkets"]}


def i_multi(snap: dict) -> dict | None:
    mu = snap.get("multi") or {}
    total = snap.get("themes_total") or 0
    if not mu or total < 3:
        return None
    caps = {c["s"]: c["cap"] or 0 for c in snap["cos"]}
    names = {c["s"]: c["name"] for c in snap["cos"]}
    order = sorted(((s, k) for s, k in mu.items() if s in names), key=lambda kv: (-kv[1], -caps.get(kv[0], 0), names[kv[0]]))
    if not order or order[0][1] < 3:
        return None
    s, k = order[0]
    also = sum(1 for _, x in order if x >= 2)
    t = f"{adj(snap['region'])} {things(snap['label'], plural=False)}"
    lines = [f"{also:,} of the {snap['n']:,} {things(snap['label'])} also sit in at least one other StratLab theme."]
    nxt = [kv for kv in order[1:3] if kv[1] >= 2]
    if nxt:
        lines.append("Next: " + ", ".join(f"{names[x]} ({n_word(kk, 'theme')})" for x, kk in nxt) + ".")
    return {"type": "multi",
            "hook": f"{names[s]} shows up in {k} of StratLab's {total} {adj(snap['region'])} themes, more than any other {t}.",
            "lines": lines,
            "short": f"{names[s]} sits in {k} of StratLab's {total} {adj(snap['region'])} themes, the most of the group.",
            "card": _card(f"{names[s]} is in {k} themes", f"{adj(snap['region'])} {things(snap['label'])} by how many of StratLab's {total} {adj(snap['region'])} themes list them",
                          [{"label": names[x], "value": kk, "text": n_word(kk, "theme")} for x, kk in order[:5]], "", kind="counts"),
            "tags": ["Investing"]}


INSIGHTS = {"concentration": i_concentration, "movers": i_movers, "profit": i_profit, "spread": i_spread, "versus": i_versus, "multi": i_multi,
            "top": i_top}


# ---------- the guard: every number traces to the snapshot ----------
def figures(snap: dict) -> set[str]:
    """Every figure a post about this snapshot may say, worked out from the snapshot's own data: its counts, its dates, each company's value,
    the sums and shares of the largest, the moves, the profit and growth counts, the other market's, the size bands, the theme counts."""
    out: set[str] = set()
    r = snap["region"]
    n = snap["n"]
    vs = valued(snap)

    add = out.add

    def addm(v: float) -> None:              # a value in the market's money, and a rupee value's dollar figure
        add(money(r, v))
        if r == "IN" and snap.get("fx"):
            add(usd_text(crore_to_musd(v, snap["fx"])))
    for d in (snap.get("close"), (snap.get("heat") or {}).get("day"), (snap.get("other") or {}).get("close")):
        if day_text(d):
            add(day_text(d))
    add(f"{n:,}")
    add(f"{len(vs):,}")
    for j in range(1, 11):                     # "the 3 largest", "the 10 largest", "the other 65"
        add(str(j))
        if len(vs) - j >= 0:
            add(f"{len(vs) - j:,}")
    for c in snap["cos"]:
        if c["cap"]:
            addm(c["cap"])
    if vs:
        total = sum(c["cap"] for c in vs)
        addm(total)
        for j in range(1, min(10, len(vs)) + 1):
            part = sum(c["cap"] for c in vs[:j])
            addm(part)
            add(pct(100 * part / total))
        if len(vs) > 5:
            addm(sum(c["cap"] for c in vs[5:]))
        mid = median([c["cap"] for c in vs])
        addm(mid)
        add(times(vs[0]["cap"] / mid))
        for _, k in _band_counts(snap):
            add(f"{k:,}")
        out |= BAND_FIGURES
    h = snap.get("heat") or {}
    for x in list((h.get("m1") or {}).values()) + list((h.get("ytd") or {}).values()):
        add(move(x))
        add(move(x)[1:])
    if h.get("m1"):
        add(f"{len(h['m1']):,}")
        add(f"{sum(1 for x in h['m1'].values() if x > 0):,}")
    p, mp, g, mg = _fin_counts(snap)
    if mp:
        for x in (p, mp, mp - p, g, mg, mg - g):
            add(f"{x:,}")
        add("3")
    o = snap.get("other")
    fx = snap.get("fx")
    if o:
        add(f"{o['n']:,}")
        for c in o.get("top") or []:
            add(money(o["region"], c["cap"]))
    if fx:
        add(f"₹{fx:,.2f}")
        add(f"{fx:,.2f}")
        pool = [(c, r) for c in vs[:3]] + [(c, o["region"]) for c in (o or {}).get("top") or []]
        usd = []
        for c, reg in pool:
            u = usd_of(c, reg, fx)
            usd.append((reg, u))
            add(usd_text(u))
        for ra, ua in usd:
            for rb, ub in usd:
                if ra != rb and ub:
                    add(times(ua / ub))
    mu = snap.get("multi") or {}
    if mu:
        add(f"{snap.get('themes_total') or 0:,}")
        for k in mu.values():
            add(f"{k:,}")
        add(f"{sum(1 for k in mu.values() if k >= 2):,}")
    out.discard("")
    return out


DATE_RX = re.compile(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4}\b")
MONEY_RX = re.compile(r"<?₹\d+(?:,\d{2,3})*(?:\.\d+)?(?: lakh crore| crore)?|<?\$\d+(?:,\d{3})*(?:\.\d+)?[TBM]\b")
NUM_RX = re.compile(r"[+−-]?\d+(?:,\d{3})*(?:\.\d+)?%?")


def trace(text: str, snap: dict) -> list[str]:
    """The numbers in `text` that don't come from `snap` (empty when every one does). Company and theme names, the link and the hashtags
    are not figures and are set aside first."""
    allowed = figures(snap)
    t = re.sub(r"https?://\S+", " ", str(text or ""))
    t = re.sub(r"#\w+", " ", t)
    names = sorted({c["name"] for c in snap["cos"]} | {snap["label"]} | {c["name"] for c in (snap.get("other") or {}).get("top") or []},
                   key=len, reverse=True)
    for nm in names:
        if nm and re.search(r"\d", nm):
            t = t.replace(nm, " ")
    bad: list[str] = []
    for rx in (DATE_RX, MONEY_RX):
        for m in rx.finditer(t):
            if m.group(0) not in allowed:
                bad.append(m.group(0))
        t = rx.sub(" ", t)
    for m in NUM_RX.finditer(t):
        tok = m.group(0)
        plain = tok.lstrip("+−-") if not tok.endswith("%") else tok
        if tok not in allowed and plain not in allowed and plain.replace("-", "−") not in allowed:
            bad.append(tok)
    return bad


# ---------- the post ----------
def _tag(word: str) -> str:
    w = re.sub(r"[^A-Za-z0-9 ]", " ", word)
    parts = [p for p in w.split() if p]
    if not parts:
        return ""
    tag = "".join(p[:1].upper() + p[1:] for p in parts)
    return tag if len(tag) <= 24 else parts[0][:1].upper() + parts[0][1:]


def hashtags(snap: dict, kind_tags: list[str]) -> list[str]:
    """3 to 5: the theme's own words ("Aerospace", "Defense"), the market ("USStocks", "IndianStocks"), the insight's."""
    words = [x for x in re.split(r"\s*(?:,|&|\band\b|/)\s*", snap["label"]) if x.strip()]
    out: list[str] = []
    for w in words[:2]:
        t = _tag(w)
        if t and t.lower() not in (x.lower() for x in out):
            out.append(t)
    out.append("USStocks" if snap["region"] == "US" else "IndianStocks")
    for t in kind_tags + ["StockMarket"]:
        if len(out) >= 5:
            break
        if t.lower() not in (x.lower() for x in out):
            out.append(t)
    return ["#" + t for t in out[:5]]


def order_for(avoid: list[str] | None) -> list[str]:
    """The insight types in the order to try: the one after the last used first, the last used ones at the end (consecutive posts differ)."""
    avoid = [a for a in (avoid or []) if a in TYPES]
    if not avoid:
        return list(TYPES)
    i = TYPES.index(avoid[0])
    ring = list(TYPES[i + 1:] + TYPES[:i + 1])
    return [t for t in ring if t not in avoid] + [t for t in ring if t in avoid]


def compose(snap: dict, ins: dict, link: str, support: dict | None = None) -> str:
    lines = list(ins["lines"])
    if support and len(lines) < 3 and support.get("short"):
        lines.append(support["short"])
    lines = lines[:4]
    rev = ", with market value and revenue" if snap.get("revenue_any") else ", with market value"
    tags = hashtags(snap, ins.get("tags") or [])
    body = [ins["hook"], "\n".join(f"→ {x}" for x in lines), f"All {snap['n']:,} companies{rev}, free:\n{link}", " ".join(tags), NOT_ADVICE]
    return "\n\n".join(body[:3]) + "\n\n" + body[3] + "\n" + body[4]


def build(snap: dict, link: str, avoid: list[str] | None = None, lint=None) -> dict | None:
    """The post: {"text", "insight", "card"}, the first insight type in order_for(avoid) with data and a fit post, else the largest companies;
    None when nothing fits. Each candidate passes the lint (`lint(text)` -> the banned words found), the length and trace()."""
    avail = {t: INSIGHTS[t](snap) for t in order_for(avoid)}
    tried = [t for t in order_for(avoid) if avail.get(t)] + [FALLBACK]
    for t in tried:
        ins = avail.get(t) if t != FALLBACK else INSIGHTS[FALLBACK](snap)
        if not ins:
            continue
        support = next((avail[x] for x in ("concentration", "versus", "multi", "movers") if x != t and avail.get(x)), None)
        if t == "versus":                    # a post about two markets: a fact of one market alone would be ambiguous beside it
            support = None
        if t in ("concentration", "spread"):
            support = next((avail[x] for x in ("movers", "versus", "multi", "profit") if avail.get(x)), None)
        text = compose(snap, ins, link, support)
        if len(text) > LIMIT:
            text = compose(snap, {**ins, "lines": ins["lines"][:2]}, link, None)
        card = ins["card"]
        card_text = " ".join([card["title"], card["sub"], card["note"]] + [f"{b['label']} {b['text']}" for b in card["bars"]])
        if len(text) > LIMIT or (lint and (lint(text) or lint(card_text))) or trace(text, snap) or trace(card_text, snap):
            continue
        return {"text": text, "insight": ins["type"], "card": card}
    return None
