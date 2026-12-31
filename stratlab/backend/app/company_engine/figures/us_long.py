"""R211: a US company's ten-year statements kept for its deck, as an Indian company's are (figures/keep.py).

The live US decks of 23 Dec printed five years with no valuation over time and one exit multiple: nothing ever wrote a US company's long piece,
so its deck was built from its stored page (five years, no capex, no earnings a share). `page_of` shapes the figures sec.SEC.company already
read (its figures filed with the SEC, up to twelve years) as the page keep.piece_of keeps, and `keep` stores them under the same kind
("company:long"), one entry a company, no read of its own. The idle turn's upkeep then treats a US company as it does an Indian one (its
month-end closes, the market's index: figures/upkeep).

What is added to the tables as sec.build gives them: the year's ROCE (sec.ratios' own arithmetic, by year) and each quarter's earnings a share.
What is left out: earnings a share that are not in dollars a listed share on today's share basis (`eps_basis`): a filer in another currency,
depositary shares, a listed class whose count is not known, and a figure whose share count (profit over it) is far from today's. A split after
the latest annual report (the price history lists it) puts the years' earnings a share on today's basis; a quarter's from before a split is
left out, never guessed.

Its results days are the days of its earnings releases (8-K, item 2.02) in its filing list, for the share's and the index's move on each
(figures/price)."""
from __future__ import annotations

from . import keep as K

NEAR = (0.5, 2.0)                # a year's or quarter's own share count over today's: outside this the earnings a share are on another basis
EPS_ROW = "EPS in $"


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def split_factor(p: dict, splits: list[dict] | None) -> float:
    """How many of today's shares one of the latest annual report's shares is: the splits listed after the day it was filed (pure), or after the day of the
    quarterly report whose count its earnings a share are put on already (sec.counted_to)."""
    from ...intel.sec import _split_like
    filed = max(str(p.get("annual_filed") or "")[:10], str(p.get("eps_counts_to") or "")[:10])
    k = 1.0
    for s in splits or []:
        d, n, m = str(s.get("date") or "")[:10], _n(s.get("numerator")), _n(s.get("denominator"))
        if filed and d > filed and n and m and n > 0 and m > 0 and _split_like(n / m):     # a spin-off's price adjustment (1,281-for-1,000) is none
            k *= n / m
    return k


def _near(profit, eps, shares: float) -> bool:
    """Whether earnings a share are on today's share basis: the count they imply ($ million over $ a share: million shares) near today's. A
    figure too small to imply one is taken as it is."""
    if profit is None or eps is None:
        return False
    if abs(eps) < 0.05 or not profit:
        return True
    n = profit * 1e6 / eps
    return n > 0 and NEAR[0] <= n / shares <= NEAR[1]


def eps_basis(p: dict, splits: list[dict] | None = None) -> tuple[list, list]:
    """(the years' earnings a share, the quarters') in dollars a listed share on today's basis, None where not (see the module's note)."""
    pl, q = p.get("pl") or {}, p.get("quarters") or {}
    rows = pl.get("rows") or {}
    years = [_n(v) for v in rows.get(EPS_ROW) or []]
    quarters = [_n(v) for v in p.get("eps_quarters") or []]
    none = [None] * len(pl.get("cols") or []), [None] * len(q.get("cols") or [])
    shares = _n(p.get("shares"))
    if (p.get("currency") or "USD") != "USD" or p.get("ads_ratio") or p.get("ads_unread") or not shares or shares <= 0:
        return none
    k = split_factor(p, splits)
    years = [round(v / k, 4) if v is not None else None for v in years]
    profit = [_n(v) for v in rows.get("Net Profit") or []]
    stated = [(pr, e) for c, pr, e in zip(pl.get("cols") or [], profit, years) if str(c).upper() != "TTM" and pr and e and abs(e) >= 0.05]
    if not stated or not _near(*stated[-1], shares):
        return none                        # the latest year's own count is not today's: another class's figure, or a split not known
    q_profit = [_n(v) for v in (q.get("rows") or {}).get("Net Profit") or []]
    # a quarter's count is set beside the latest year's own, so a share issue or buy-back over three years is not read as a split
    base = stated[-1][0] * 1e6 / stated[-1][1]
    quarters = [e if _near(pr, e, base) else None for pr, e in zip(q_profit, quarters)]
    return years, quarters if len(quarters) == len(q.get("cols") or []) else none[1]


def roce_by_year(p: dict) -> dict:
    """{year column: ROCE %} as sec.ratios works out the latest year's: operating profit over the year's equity and borrowings (pure)."""
    pl, bal = p.get("pl") or {}, p.get("balance") or {}

    def at(table, label):
        return dict(zip(table.get("cols") or [], [_n(v) for v in (table.get("rows") or {}).get(label) or []]))
    op, dep, eq, debt = at(pl, "Operating Profit"), at(pl, "Depreciation"), at(bal, "Equity"), at(bal, "Borrowings")
    out = {}
    for c in bal.get("cols") or []:
        o, d, e, b = op.get(c), dep.get(c), eq.get(c), debt.get(c)
        if None not in (o, d, e, b) and e > 0 and e + b > 0:
            out[c] = round((o - d) / (e + b) * 100, 1)
    return out


def page_of(p: dict, splits: list[dict] | None = None, fetched_at: str = "") -> dict | None:
    """The figures of sec.SEC.company in the shape keep.piece_of keeps (pure); None without a results table."""
    pl, bal, q = p.get("pl") or {}, p.get("balance") or {}, p.get("quarters") or {}
    if not pl.get("cols"):
        return None
    eps, eps_q = eps_basis(p, splits)
    rows = {k: v for k, v in (pl.get("rows") or {}).items() if not str(k).startswith("EPS")}
    if any(v is not None for v in eps):
        rows[EPS_ROW] = eps
    q_rows = dict(q.get("rows") or {})
    if any(v is not None for v in eps_q):
        q_rows[EPS_ROW] = eps_q
    # R217: the lines its page does not print (sec.more_lines: interest, profit before tax, the tax rate, other assets and liabilities, the financing
    # cash flow), each a figure a year; a results table with a TTM column has no such figure for it
    more = p.get("more") or {}
    rows.update({k: [*v, *([None] * (len(pl["cols"]) - len(v)))] for k, v in (more.get("pl") or {}).items() if k not in rows})
    roce = roce_by_year(p)
    days = sorted({str(d.get("at") or "")[:10] for d in p.get("documents") or [] if isinstance(d, dict) and d.get("kind") == "earnings_release" and d.get("at")})
    from ...results_react import session_on
    whens = {str(d["at"])[:10]: c for d in reversed(p.get("documents") or []) if isinstance(d, dict) and d.get("kind") == "earnings_release" and d.get("accepted")
             and (c := session_on("US", d["accepted"], str(d["at"])[:10]))}
    return {"results_days": days, **({"scale_left_out": p["scale_left_out"]} if p.get("scale_left_out") else {}), **({"balance_now": p["balance_now"]} if p.get("balance_now") else {}), **({"results_when": whens} if whens else {}), "basis": "consolidated", "name": p.get("name") or "", "industry_path": p.get("industry_path") or [], "about": p.get("about") or "",
            "bank": bool(p.get("bank")), "unit": p.get("unit") or "$ million", "url": p.get("url") or "", "fetched_at": fetched_at,
            "pl": {"cols": pl["cols"], "rows": rows},
            "balance": {"cols": bal.get("cols") or [], "rows": {("Cash Equivalents" if k == "Cash" else k): v for k, v in {**(bal.get("rows") or {}), **(more.get("balance") or {})}.items()}},
            "cashflow": {**(p.get("cashflow") or {}), "rows": {**((p.get("cashflow") or {}).get("rows") or {}), **(more.get("cashflow") or {})}} if p.get("cashflow") else None, "quarters": {"cols": q.get("cols") or [], "rows": q_rows},
            **({"ratios_table": {"cols": list(bal.get("cols") or []), "rows": {"ROCE %": [roce.get(c) for c in bal.get("cols") or []]}}} if roce else {})}


def keep(symbol: str, p: dict, splits: list[dict] | None = None, store=None, now: str | None = None) -> dict | None:
    """Keep a US company's long piece from its figures just read; what was stored, or None (the same as the stored piece, or no results
    table). Never raises."""
    try:
        from datetime import datetime, timezone
        now = now or datetime.now(timezone.utc).isoformat(timespec="minutes")
        page = page_of(p, splits, now)
        return K.keep("US", symbol, page, store=store, now=now) if page else None
    except Exception as e:
        print("company long: not kept: US", symbol, type(e).__name__, str(e)[:100])
        return None


def kept(symbol: str) -> bool:
    """Whether a long piece is kept for the company (the store's index only)."""
    from ... import computed
    want = f"US:{symbol}"
    return any(str(e.get("label") or "") == want for e in (computed.index(K.KIND).get("entries") or {}).values())
