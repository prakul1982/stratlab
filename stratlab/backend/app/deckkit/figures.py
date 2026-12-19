"""One way of printing figures (rm199: moved unchanged from deck.py; the blog's research charts and a theme's money table print the same
way): percentages and multiples (`_pc`, `_times`), a median with its base (`_medn`, MIN_BASE), whole figures (`whole_figures`,
`_whole_rows`), columns that are empty everywhere dropped (`drop_empty`), a theme's population counts (`population`), the value chain's
notes and bar marks, Excel's Indian grouping (`INDIAN_FORMAT`), one money unit for a table (`one_money_unit`) and a theme's funds
(`theme_funds`)."""
from __future__ import annotations

import re

from ..intel.theme_data import f1

# the app's tokens (frontend/src/styles.css :root) the value chain's bars are marked in (bar_marks)
MUTED = "5C574D"
BLUE, UP, DOWN = "1F4FB5", "0F7452", "B23B3B"


# a spreadsheet number format for Indian grouping: 1,23,45,678 from a crore, 1,23,456 from a lakh (DD-053)
INDIAN_FORMAT = "[>=10000000]##\\,##\\,##\\,##0;[>=100000]##\\,##\\,##0;##,##0"


MINUS = "−"                                 # one minus sign in every figure (the real one), never a hyphen beside it


def _pc(v, signed=False) -> str:
    """12.3%, −4.0% (signed: +12.3%); a figure that rounds to zero has no sign."""
    if v is None:
        return "–"
    # r69e (LIVE13A-010, the live Semiconductors deck p.8: "Semiconductor equipment 18.3%" in the headline over its own table row "18.2%"):
    # one rounding for every figure, a half up as the sentences' (theme_data.f1), never Python's half-to-even of the float
    text = f1(abs(v))
    neg = v < 0 and float(text) != 0
    sign = MINUS if neg else '+' if signed and float(text) != 0 else ''
    if float(text) >= 1000:          # deck101 (the live R99 decks: "+4520.4%", "−7026.0%"): thousands set apart, as every other figure's are
        whole, _, dec = text.partition(".")
        text = f"{int(whole):,}" + (f".{dec}" if dec else "")
    return f"{sign}{text}%"


def _times(v, dp: int = 1) -> str:
    """2.4x, −0.35x; a multiple that rounds to zero has no sign ("0.00x", never "−0.00x" or "-0.00x")."""
    if v is None:
        return "–"
    text = f"{abs(v):.{dp}f}"
    return f"{MINUS if v < 0 and float(text) != 0 else ''}{text}x"


def _cell_text(v) -> str:
    return v["text"] if isinstance(v, dict) and "text" in v else ("" if v is None else str(v))


def population(v: dict) -> dict:
    """e54 (R54, the owner's review: Medical devices' "76 companies with figures" against layers adding up to 100, hospital operators among
    them): the deck's companies with figures by population, each once: {"core" (confirmed, with figures, not adjacent: every theme total and
    median is of these), "adjacent" (adjacent participants with figures, shown in their layers, in no theme figure), "adjacent_layers"}."""
    adj = {x.get("symbol") for x in v.get("adjacent") or [] if x.get("symbol")}
    seen, core, side = set(), 0, 0
    for b in v.get("layers") or []:
        for c in b.get("companies") or []:
            s_ = c.get("symbol")
            if not s_ or s_ in seen or c.get("status") == "unverified" or (c.get("revenue") is None and c.get("profit") is None):
                continue
            seen.add(s_)
            if s_ in adj or c.get("adjacent"):
                side += 1
            else:
                core += 1
    return {"core": core, "adjacent": side, "adjacent_layers": [b["layer"] for b in v.get("layers") or [] if b.get("adjacent") and b.get("layer")]}


def adjacent_label(name: str, adjacent) -> str:
    """e54: a layer's name in a table or chart of layers, marked when it is an adjacent layer (shown, in no theme total, median or ranking)."""
    return f"{name} (adjacent)" if adjacent else name


ADJACENT_NOTE = ("A layer marked (adjacent): most of its companies' principal business is another kind than the theme's core members'; shown, "
                 "in no total, median or ranking of the theme.")


# a figure that is a whole number prints whole: "15.0%" is 15%, "43.0x" is 43x, "0.0 pts" is 0 pts; any other keeps its one decimal. Only a
# figure followed by its unit, a separator or the end, so a name like "Web 3.0 Ltd" is left as written
_WHOLE = re.compile(r"(?<![\w.,])(\d[\d,]*)\.0(?![\d.])(?=%|x\b| ?(?:pts|points|tn|bn|m|cr|lakh|crore|trillion|billion|million|units)\b|\s*$|[,;:)\]](?!\d)|\s(?![A-Za-z]))")


# one money format (R23: "$1,947.2 bn" beside "$4,498 bn"): an amount of 1,000 bn or more prints with no decimal
_BIG_BN = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+)\.(\d+)(?= (?:bn|billion)\b)")


def _big_bn(m) -> str:
    from decimal import ROUND_HALF_UP, Decimal
    v = Decimal(m.group(1).replace(",", "") + "." + m.group(2)).quantize(Decimal("1"), ROUND_HALF_UP)
    return f"{int(v):,}"


# LIVE7A-014 (the live Automotive deck: "36%" beside "35.9%", "27x" beside "27.8x"): a whole figure keeps its ".0" where a figure of the same
# unit beside it (in the same text, the same table column or the same chart) has a decimal, so one place never mixes the two precisions
_DECIMAL = re.compile(r"(?<![\w.,])\d[\d,]*\.(?:[1-9]\d*|0\d*[1-9]\d*)(%|x\b| ?(?:pts|points)\b)")


def _unit(u: str) -> str:
    u = u.strip()
    return "pts" if u in ("pts", "points") else u


def decimal_units(*texts) -> set:
    """The units ("%", "x", "pts") that some figure of these texts prints with a decimal other than ".0"."""
    out = set()
    for t in texts:
        if isinstance(t, dict):
            t = t.get("text") or t.get("group") or ""
        if isinstance(t, str):
            out |= {_unit(m.group(1)) for m in _DECIMAL.finditer(t)}
    return out


def whole_figures(text, keep=None, tokens=None):
    """A text with every whole figure printed whole (the owner, 7 Nov: 149 "15.0%"-like figures in one deck) and every amount of 1,000 bn or
    more with no decimal; anything else as it is. LIVE7A-014: not a figure whose unit (%, x, pts) has a figure with a decimal in the same text
    or in `keep` (the units its table column or chart print with one), so "19.6% to 20.0%" stays as it is. deck181 (RC9, the live Insurance
    deck: "Revenue together grew +7%" over a table's "+7.0%"): nor a figure the page's tables or tiles print with its ".0" (`tokens`)."""
    if not isinstance(text, str):
        return text
    text = _BIG_BN.sub(_big_bn, text)
    held = decimal_units(text) | set(keep or ())

    def one(m):
        tail = text[m.end():m.end() + 7].lstrip()
        u = "%" if tail.startswith("%") else "x" if re.match(r"x\b", tail) else "pts" if re.match(r"(?:pts|points)\b", tail) else ""
        return m.group(0) if u and (u in held or (tokens and f"{m.group(0)}{'' if u in ('%', 'x') else ' '}{u}" in tokens)) else m.group(1)
    return _WHOLE.sub(one, text)


def _whole_cell(x, keep=None):
    if isinstance(x, dict):
        return {**x, **({"text": whole_figures(x["text"], keep)} if "text" in x else {}), **({"group": whole_figures(x["group"])} if "group" in x else {})}
    return whole_figures(x, keep)


def _whole_rows(rows: list) -> list:
    """A table's rows through whole_figures, each column printing its figures with one precision (LIVE7A-014)."""
    lists = [r for r in rows if isinstance(r, list)]
    cols = max((len(r) for r in lists), default=0)
    keep = [decimal_units(*[r[j] for r in lists if j < len(r)]) for j in range(cols)]
    return [_whole_cell(r) if isinstance(r, dict) else [_whole_cell(x, keep[j] if j < len(keep) else None) for j, x in enumerate(r)] for r in rows]


MIN_BASE = 3                     # companies a median needs to be shown as one (R20: "median of 2" is two values, shown as they are)


def _medn(st, of: int | None = None, f=lambda v: _pc(v), n: int | None = None, value=None) -> str:
    """A median with its base (R20): "–" when no company has the figure; "– (2 of 6)" when fewer than MIN_BASE do (the companies' own values
    are beside it); the median with "(5 of 6)" when it is of fewer companies than the `of` it stands for (R25: "N of M" wherever a count is
    shown beside the group's own, never "6" beside "15% (5)")."""
    if st is not None:
        n, value = st.get("n") or 0, st.get("median")
    if value is None or not n:
        return "–"
    base = f" ({n} of {of})" if of and n < of else f" ({n})"
    if n < MIN_BASE:
        return "–" + base
    return f(value) + (base if of and n < of else "")


def drop_empty(head: list, rows: list, widths: list, numeric: list | None = None, keep=(0,)) -> tuple:
    """(head, rows, widths, numeric) without the columns that are empty or "–" in every row (the owner: "Never a column that is '–' for
    every row: drop it"); the columns in `keep` always stay. Heading rows ({"group"}) pass as they are."""
    plain = [r for r in rows if not isinstance(r, dict)]
    # r67e (the owner's review of the live R65 P&C deck, P2: "drop metric columns that are empty"): a median of too few companies to give one,
    # "– (1 of 15)", is no figure either
    # deck105 (LIVE20A-018, Semiconductors' tables of mostly "n/a"): a column empty in more than SPARSE_SHARE of at least SPARSE_ROWS rows goes too
    def filled(i):
        got = sum(1 for r in plain if not _EMPTY_CELL.match(_cell_text(r[i]).strip()))
        return got > 0 and (len(plain) < SPARSE_ROWS or (len(plain) - got) / len(plain) <= SPARSE_SHARE)
    cols = [i for i in range(len(head)) if i in keep or filled(i)]
    pick = lambda xs: [xs[i] for i in cols]       # noqa: E731
    return (pick(head), [r if isinstance(r, dict) else pick(r) for r in rows], pick(widths), pick(numeric) if numeric else None)


_EMPTY_CELL = re.compile(r"^(?:–(?: \(\d[\d,]* of \d[\d,]*\))?|n/a|n\.a\.)?$", re.I)


SPARSE_SHARE, SPARSE_ROWS = 0.8, 5


def is_lender_set(cos: list) -> bool:
    """Whether most of these companies are banks, lenders or insurers (their figures are read on lenders' measures)."""
    cos = [c for c in cos or [] if c.get("status") != "unverified"]
    return bool(cos) and sum(1 for c in cos if c.get("bank")) * 2 >= len(cos)


# ---------- R25 (the owner's outside review of the R23 decks): one floor for comparisons, "N of M", every sentence checked, how figures are built ----------
def companies_cell(n: int, listed: int | None) -> str:
    """A layer's "Companies" cell in a table of layers (lane m1, the live R32 Semiconductors deck: "15" here, "14 of 17" on the layer's page
    and in the appendix): the companies in its calculations, "of" those its page lists where that is more, so the two scopes are named
    wherever they differ; each median beside it is "of" the first."""
    return f"{n} of {listed}" if listed and listed > n else str(n)


COMPANIES_NOTE = "Companies: those in the layer's calculations, “of” those the layer lists where some are left out (who and why: the layer's page)."


def _of_n(n: int, of: int | None) -> str:
    """A count beside its group's own: "5 of 6" when the figure is of fewer companies than the group has, else "5" (R25)."""
    return f"{n} of {of}" if of and n < of else str(n)


def unranked_words(chain: dict) -> str:
    """"Shown, not ranked: A, a different kind of business; B and C, fewer than 5 companies with the figure." (m2: each layer a table or
    chart shows a median of beside a ranking that leaves it out, with why, theme_data.unranked_rows); "" when every shown layer is ranked."""
    by: dict = {}
    for r in chain.get("unranked") or []:
        by.setdefault(r["why"], []).append(r["layer"])
    join = lambda xs: xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]      # noqa: E731
    return ("Shown, not ranked: " + "; ".join(f"{join(xs)}, {why}" for why, xs in by.items()) + ".") if by else ""


def compare_note(chain: dict, key: str) -> str:
    """The value chain's footnote on how layers are compared: the one floor of a ranking (theme_data.HEADLINE_MIN: the headline's and the
    marks', m2: the footnote said 3 while the headline ranked on 5), each shown layer that is not ranked with why, and the floor a median
    is shown on (theme_data.COMPARE_MIN)."""
    from ..intel.theme_data import COMPARE_MIN, HEADLINE_MIN, MEASURE_WORDS
    what = MEASURE_WORDS.get(key, "EBITDA margin")
    shown = f" A median is shown for {COMPARE_MIN} companies or more."
    un = unranked_words(chain)
    if chain.get("highest"):
        return (f"Highest median {what} in green, lowest in red, among the layers ranked: those with at least {HEADLINE_MIN} companies with the figure"
                + (" and one kind of business" if "one kind of business" in str(chain.get("line") or "") else "")
                + (f". {un}" if un else "; any other layer is shown, not ranked.") + shown)
    return f"A layer is ranked only on a median of at least {HEADLINE_MIN} companies with the figure; a layer with fewer is shown, not ranked." + shown


def bar_marks(chain: dict, charted: list, key: str) -> tuple[list, list]:
    """(labels, colours) of the value chain's bars (m2: the chart marks what the headline does not rank): each layer with its count, an
    unranked one with "not ranked" in its label and a grey bar; the highest green, the lowest red, the other ranked layers blue."""
    mark = {chain.get("highest"): UP, chain.get("lowest"): DOWN}
    out = {r["layer"] for r in chain.get("unranked") or []} if chain.get("highest") else set()
    # e54: an adjacent layer said so in its label (shown, in no theme figure)
    cats = [f"{r['layer']} ({_of_n(r.get(key + '_n') or 0, r.get('n'))}{', adjacent' if r.get('adjacent') else ''}"
            f"{', not ranked' if r['layer'] in out else ''})" for r in charted]
    return cats, [MUTED if r["layer"] in out else mark.get(r["layer"], BLUE) for r in charted]


# deck101 (the live R99 decks' "Funds that track the theme": Alcoholic beverages' NIFTYBEES (the Nifty 50), CONSUMBEES and MAFANG (a NYSE FANG+
# fund), Airlines' CPSE ETF and Nifty Midcap 100, Media's MAFANG, Insurance's and Utilities' BANKBEES, Hotels and casinos' JETS (airlines),
# Medical devices' IBB and PPH (biotech, pharma)): the AI names funds, and the lookup finds whatever listed fund its words come nearest; a fund
# is said to track the theme only when its own name says the theme's work: a word of the theme's name, or a word of a kind of fund that holds
# such companies (FUND_KINDS: a fund word, then the theme words it stands for)
FUND_HOUSE = frozenset("""nippon india indian etf etfs bees nifty ishares spdr state street ss vanguard invesco global first trust fidelity msci motilal
    oswal mirae asset icici prudential hdfc kotak axis groww amplify direxion daily bull bear shares share ark vaneck schwab sprott us usa u s nyse
    arca nasdaq bse new age ex the and of fund index select sector innovation revolution sp x lt capital powershares proshares wisdomtree
    xtrackers franklin goldman sachs jpmorgan dimensional nuveen principal""".split())


THEME_STOP = frozenset("and companies company other makers maker services service producers producer operators operator owners owner firms the of "
                       "for larger smaller theme india us".split())


FUND_KINDS = (({"health", "healthcare"}, {"hospital", "hospitals", "pharma", "pharmaceutical", "medical", "biotech"}),
              ({"realty", "reit", "reits", "property", "real", "estate"}, {"realty", "real", "estate", "reit", "property"}),
              ({"uranium"}, {"nuclear"}),
              ({"transport", "transportation"}, {"railroad", "railroads", "trucking", "freight", "logistic", "logistics", "shipping", "airline", "port", "ports"}),
              ({"energy"}, {"oil", "gas", "coal", "power", "renewable", "utility", "utilities"}),
              ({"leisure", "entertainment"}, {"hotel", "hotels", "casino", "casinos", "tourism", "media", "entertainment"}),
              ({"infra", "infrastructure"}, {"cement", "construction", "building", "port", "ports"}),
              ({"consumption"}, {"consumer", "fmcg", "durable", "durables", "retail"}),
              ({"financial", "financials", "finance"}, {"lender", "lenders", "insurance", "insurer", "insurers", "nbfc", "nbfcs", "fintech"}))


def _fund_words(text: str, stop) -> set:
    t = re.sub(r"\b([Nn]on)[- ]", r"\1", str(text or ""))
    words = {w for w in re.findall(r"[a-z]+", t.lower()) if w not in stop and len(w) >= 3}
    return words | {w.lower() for w in re.findall(r"\b[A-Z]{2}\b", t) if w.lower() not in stop}       # "IT"


def _same_word(a: str, b: str) -> bool:
    """One word's forms: the same word, or the same first five letters (four when one is that short): "auto" and "automotive"."""
    if a == b:
        return True
    n = min(len(a), len(b), 5)
    return n >= 4 and a[:n] == b[:n]


def theme_funds(etfs: list, sector: str) -> list:
    """deck101: the funds the map names whose own name says the theme's work (see FUND_KINDS); a broad market or another sector's fund is left
    out, never said to track the theme."""
    theme = _fund_words(sector, THEME_STOP)
    out = []
    for e in etfs or []:
        if not isinstance(e, dict):
            continue
        words = _fund_words(e.get("name") or "", FUND_HOUSE)
        if any(_same_word(w, t) for w in words for t in theme) or any(
                any(_same_word(w, f) for w in words for f in fs) and any(_same_word(t, x) for t in theme for x in ts) for fs, ts in FUND_KINDS):
            out.append(e)
    return out


# r63e (LIVE10A-018, the live Private banks theme: operating figures "₹33,275 billion" beside "₹6,51,491 crore"): one money unit in a table.
# A currency's amounts filed in another scale are put in the one the table prints: rupees in crore, the deck's Indian unit; any other
# currency in the scale most of its rows file
_CURRENCY = (("₹", r"₹|rs\.?|inr|rupees?"), ("$", r"us\$|\$|usd"), ("€", r"€|eur"), ("£", r"£|gbp"))


_SCALE = (("crore", r"crores?|cr", 1e7), ("lakh", r"lakhs?", 1e5), ("billion", r"billions?|bn", 1e9), ("million", r"millions?|mn|mln|m", 1e6),
          ("thousand", r"thousands?|k", 1e3))


def money_unit(unit) -> tuple[str, str, float] | None:
    """("₹", "crore", 1e7) for "₹ Cr", "Rs crore" or "INR crore"; ("$", "million", 1e6) for "USD million"; None for a unit that is no
    amount of money (units, %, MW) or names no scale."""
    u = str(unit or "").strip().lower()
    for sym, rx in _CURRENCY:
        m = re.match(rf"^(?:{rx})\s*", u)
        if m:
            rest = u[m.end():].strip()
            for name, srx, f in _SCALE:
                if re.fullmatch(srx, rest):
                    return sym, name, f
            return None
    return None


def one_money_unit(rows: list) -> list:
    """The operating figures' rows with each currency's amounts in one scale (value, previous and year-ago; the changes are ratios and stay),
    the unit said as "₹ crore" or "$ million"; rows of a unit that is no money, and headings, as they are. Rows already in one scale are
    unchanged."""
    by: dict = {}
    for r in rows:
        mu = None if isinstance(r, dict) and "group" in r else money_unit(r.get("unit"))
        if mu:
            by.setdefault(mu[0], {}).setdefault((mu[1], mu[2]), 0)
            by[mu[0]][(mu[1], mu[2])] += 1
    to = {}
    for sym, cnt in by.items():
        if len(cnt) < 2 and not (sym == "₹" and next(iter(cnt))[0] != "crore"):
            continue
        to[sym] = ("crore", 1e7) if sym == "₹" else max(cnt.items(), key=lambda kv: (kv[1], kv[0][1] == 1e6))[0]
    if not to:
        return rows
    out = []
    for r in rows:
        mu = None if isinstance(r, dict) and "group" in r else money_unit(r.get("unit"))
        if not mu or mu[0] not in to or mu[1] == to[mu[0]][0]:
            out.append(r)
            continue
        k = mu[2] / to[mu[0]][1]
        out.append({**r, "unit": f"{mu[0]} {to[mu[0]][0]}", "unit_filed": r.get("unit"),
                    **{f: round(r[f] * k, 2) for f in ("value", "prev", "year_ago") if isinstance(r.get(f), (int, float))}})
    return out
