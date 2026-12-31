"""Is the edge real? Four checks on a backtest, and a plain-English verdict.

1. Unseen data: split the test period 70/30 and trade each part with fresh capital.
   A real edge keeps making money on the part it wasn't tuned on.
2. Nearby settings: nudge the indicator lengths up and down (and an India VIX
   cut-off, when the rules have one). If only the exact settings you picked make
   money, the result is probably a lucky fit.
3. Bad-luck drawdown: reshuffle the order of the trades 1,000 times. The worst
   falls show how deep a drawdown the same trades could have produced.
4. Enough trades: under 15 trades, luck dominates; 30+ is a fair sample.
All returns are after costs."""
import copy
import re

import numpy as np

from ..models import Ref
from .core import SPLIT, TF_MIN, Ctx, simulate, write_off
from .indicators import MARKET, params, ref_name

SHUFFLES = 1000
SHUFFLE_BLOCK = 2_000_000
PERIOD_TYPES = {"sma", "ema", "rsi", "vwap", "macd", "macd_signal", "macd_hist",
                "bb_upper", "bb_mid", "bb_lower", "supertrend", "stage",
                "adx", "stoch_k", "atr_pct", "dc_upper", "dc_lower", "vol_sma"}
NUDGES = (0.6, 0.8, 1.0, 1.2, 1.4)

# each verdict in a few words, as facts about the checks (R11C-009: no "Likely a real edge." or "Probably luck."); a
# verdict's own headline is fact_headline's, with its numbers
HEADLINES = {
    "edge": "Passed the checks.",
    "mixed": "Mixed check results.",
    "luck": "Failed a robustness check.",
    "not_enough": "Too few trades.",
    "no_edge": "Lost money after costs.",
}


def _ret(equity: list[float], capital: float) -> float:
    return (equity[-1] / capital - 1) * 100 if equity else 0.0


def _years(bars: list[dict], a: int, b: int) -> float:
    try:
        from datetime import datetime
        t0, t1 = datetime.fromisoformat(bars[a]["t"]), datetime.fromisoformat(bars[b]["t"])
        return max((t1 - t0).days / 365.25, 1 / 365.25)
    except (IndexError, ValueError):
        return 0.0


def _year_label(bars: list[dict], i: int) -> str:
    return str(bars[i]["t"])[:4]


# the fewest trades in the unseen part that can pass the check (R6O-010: "Passed ... 3 trades +1.1%"). Below five, one
# or two trades decide the sign of the result: with three, a single winner can turn the part into a profit however the
# rule does otherwise. Five is the smallest count where no one trade is more than a fifth of what is being judged.
MIN_UNSEEN_TRADES = 5


def unseen_check(trades: list[dict], open_trades: list[dict], capital: float, built: list[bool], spans: list[bool],
                 labels: tuple[str, str, str, str], split_index: int, who: str = "It", hold: float | None = None) -> dict:
    """The unseen-data check from the run's own trades: each trade counts with the part it was opened in (a trade
    opened before the split and closed after it counts with the built part), so the two parts' trades add up to the
    whole test and each part's return is the sum of its trades' P&L after costs, as a % of the starting capital. A
    trade still open at the end counts with its part at its value on the last close. `built` and `spans` hold one flag
    per trade, closed trades first, then the open ones. `hold`: buying and holding's return over the unseen part (dividends
    stored included); when given, the check passes on the excess over it, not on a profit above zero (bt114, report 026: Tata
    Steel at −29.6 points behind buy and hold passed "kept making money").
    Buying and holding is measured from the day the unseen part began, so what it is held against is too: `unseen_own`, the same
    trades' P&L as a % of what the account was worth by then. Against the starting capital a screen that had already doubled passed
    with "+71.0% against +39.2%" on unseen years in which its money grew 31.4% (31 Dec 2026)."""
    every = [*trades, *open_trades]
    n_closed = len(trades)
    part = lambda b: [t for t, x in zip(every, built) if x == b]       # noqa: E731
    b_tr, u_tr = part(True), part(False)
    ret = lambda ts: sum(t["pnl"] for t in ts) / capital * 100 if capital else 0.0    # noqa: E731
    closed_in = lambda b: sum(1 for k, x in enumerate(built) if x == b and k < n_closed)   # noqa: E731
    open_in = [("built" if x else "unseen") for k, x in enumerate(built) if k >= n_closed]
    r1, r2 = ret(b_tr), ret(u_tr)
    own = r2 / (1 + r1 / 100) if r1 > -100 else r2
    data = {"built_ret": r1, "unseen_ret": r2, "unseen_own": own, "built_trades": closed_in(True), "unseen_trades": closed_in(False),
            "open_built": open_in.count("built"), "open_unseen": open_in.count("unseen"), "spanning": sum(spans),
            "built_from": labels[0], "built_to": labels[1], "unseen_from": labels[2], "unseen_to": labels[3],
            "split_index": split_index, "hold": hold, "excess": None if hold is None else own - hold}
    # the minimum counts closed trades, as `unseen_trades` does: a trade still open isn't a result yet (rev10a)
    n, held = data["unseen_trades"], data["open_unseen"]
    if not u_tr:
        status, detail = "warn", "No trades happened in the unseen part, so it couldn't be tested there."
    elif n < MIN_UNSEEN_TRADES:
        still = f" ({held} still open)" if held else ""
        head = (f"No trades closed in the unseen part{still}" if n == 0 else
                f"Only {n} trade{'s' if n != 1 else ''} {'closed' if held else 'happened'} in the unseen part{still}")
        status, detail = "warn", (f"{head}, {'+' if own >= 0 else '−'}{abs(own):.1f}% in all: "
                                  f"too few to tell, as one or two trades decide the result. It needs at least {MIN_UNSEEN_TRADES} closed.")
    elif hold is not None:
        sign = lambda v: f"{'+' if v >= 0 else '−'}{abs(v):.1f}%"          # noqa: E731
        both = f"{sign(own)} against {sign(hold)} for buying and holding"
        if own > hold:
            status = "pass"
            detail = (f"{who} beat buying and holding on the unseen part of the period: {both}." if r2 > 0 else
                      f"{who} lost money on the unseen part of the period, but less than buying and holding: {both}.")
        else:
            status = "fail"
            detail = (f"{who} trailed buying and holding on the part of the period it hadn't seen: {both}." if r2 > 0 else
                      f"{who} lost money on the part of the period it hadn't seen: {both}.")
    elif r2 > 0:
        # "the unseen part": the rules were set before the test, so "tuned" would claim a fitting that fixed rules never had (DA-024)
        # "kept" only when the part before it made money too (31 Dec 2026: -8.1% on the part it was built on, +0.1% unseen, said "kept making money")
        status, detail = "pass", (f"{who} kept making money on the unseen part of the period." if r1 > 0 or not b_tr else
                                  f"{who} made money on the unseen part of the period, though not on the part before it.")
    else:
        status, detail = "fail", f"{who} lost money on the part of the period it hadn't seen."
    return {"id": "unseen", "title": "Unseen data", "status": status, "detail": detail, "data": data}


def unseen_hold(bars, base: dict, start: int) -> float:
    """Buying and holding over the unseen part of one instrument's test, dividends stored included."""
    from .hold import span_return
    split = base["_split"]
    view = bars[start:]
    cum = base.get("_hold_cum") or [0.0] * len(view)
    return span_return(view, cum, max(0, min(split - start, len(view) - 1)), len(view) - 1)


def check_unseen(bars, base: dict, start: int, capital: float) -> dict:
    """The unseen-data check of one instrument's backtest (`base`, from core.backtest)."""
    split = base["_split"]
    every = [*base["trades"], *([base["open_trade"]] if base.get("open_trade") else [])]
    built = [t.get("part", "built") == "built" for t in every]
    return unseen_check(base["trades"], [base["open_trade"]] if base.get("open_trade") else [], capital, built,
                        [bool(t.get("spans_split")) for t in every],
                        (_year_label(bars, start), _year_label(bars, split), _year_label(bars, split), _year_label(bars, len(bars) - 1)),
                        split - start, hold=unseen_hold(bars, base, start))


def _market_cut(c) -> tuple[str, float] | None:
    """A rule comparing India VIX (or its change %) with a number: ("india_vix", the number)."""
    for a, b in ((c.l, c.r), (c.r, c.l)):
        if a.t in MARKET and b.t == "num" and b.v is not None:
            return a.t, float(b.v)
    return None


def _param_keys(strategy) -> list[tuple[str, float]]:
    """What the check nudges, at most two: an India VIX cut-off first (a level picked to fit the past is the easiest
    lucky number to miss), then the indicator lengths."""
    keys = []
    for c in strategy.all_conds():
        cut = _market_cut(c)
        if cut and cut not in keys:
            keys.append(cut)
            break
    for c in strategy.all_conds():
        for ref in (c.l, c.r):
            if ref.t in PERIOD_TYPES:
                key = (ref.t, params(ref)[0])
                if key not in keys:
                    keys.append(key)
    return keys[:2]


def _values(key: tuple[str, float]) -> list:
    """The nudged values of a key: lengths by NUDGES; an India VIX level by the same factors to the nearest 0.5; a
    change % by 1 and 2 points either way."""
    t, v = key
    if t == "india_vix_chg":
        return [round(v + d, 2) for d in (-2, -1, 0, 1, 2)]
    if t in MARKET:
        out = []
        for f in NUDGES:
            x = round(v * f * 2) / 2 if f != 1.0 else v
            if x > 0 and x not in out:
                out.append(x)
        return out
    return _nudged(int(v))


def _nudged(p: int) -> list[int]:
    vals = []
    for f in NUDGES:
        v = max(2, int(round(p * f)))
        if v not in vals:
            vals.append(v)
    return vals


def _with(strategy, subs: dict[tuple, float]):
    s = copy.deepcopy(strategy)
    for c in s.all_conds():
        cut = _market_cut(c)
        if cut in subs:
            num = c.r if c.r.t == "num" else c.l
            num.v = subs[cut]
            continue
        for ref in (c.l, c.r):
            key = (ref.t, params(ref)[0]) if ref.t in PERIOD_TYPES else None
            if key in subs:
                ref.p = subs[key]
    return s


def check_nearby(bars, strategy, start, lot, kind, ctx, traded: bool | None = None, hold: float | None = None) -> dict:
    """`traded`: whether the exact settings made any trade (False: none at all, so there's nothing to compare). `hold`: buying and
    holding's return over the same test (dividends stored included); when given, a setting counts when it beat that, not when it
    made money (bt114, report 026)."""
    keys = _param_keys(strategy)
    if not keys:
        return {"id": "nearby", "title": "Nearby settings", "status": "skip",
                "detail": "Your rules have no indicator lengths to nudge, so this check was skipped.", "data": None}
    cap = strategy.risk.capital
    cols_key = keys[0]
    rows_key = keys[1] if len(keys) > 1 else None
    cols = _values(cols_key)
    rows = _values(rows_key) if rows_key else [None]
    grid, profitable, beat, total, yours = [], 0, 0, 0, [0, 0]
    for ri, rv in enumerate(rows):
        row = []
        for ci, cv in enumerate(cols):
            subs = {cols_key: cv}
            if rows_key:
                subs[rows_key] = rv
            _, eq = simulate(bars, _with(strategy, subs), start, None, lot, kind, ctx)
            r = _ret(eq, cap)
            row.append(round(r, 2))
            profitable += r > 0
            beat += hold is not None and r > hold
            total += 1
            if cv == cols_key[1] and (rv is None or rv == rows_key[1]):
                yours = [ri, ci]
        grid.append(row)
    won = profitable if hold is None else beat
    share = won / total
    status = "pass" if share >= 0.6 else "warn" if share >= 0.4 else "fail"
    if hold is None:
        detail = {"pass": f"{profitable} of {total} settings near yours made money too.",
                  "warn": f"{profitable} of {total} settings near yours made money: the result changes a lot with the exact numbers.",
                  "fail": f"{profitable} of {total} settings near yours made money; most lost money."}[status]
    else:
        hs = f"{'+' if hold >= 0 else '−'}{abs(hold):.1f}%"
        detail = {"pass": f"{beat} of {total} settings near yours beat buying and holding ({hs}) over the same period too.",
                  "warn": f"{beat} of {total} settings near yours beat buying and holding ({hs}): the result changes a lot with the exact numbers.",
                  "fail": f"{beat} of {total} settings near yours beat buying and holding ({hs}); most trailed it."}[status]
    if traded is False:
        # no trade with the exact settings: nothing to compare the neighbours with (R11C-006: "Failed ... Your exact
        # numbers look like a lucky fit" on a test with no trades)
        status = "skip"
        detail = (f"Your settings made no trades in this period, so there is no result of yours to compare. "
                  + (f"{profitable} of {total} settings near yours made money." if hold is None
                     else f"{beat} of {total} settings near yours beat buying and holding."))

    def label(key):
        if key[0] in MARKET:
            return ref_name(Ref(t=key[0])) + " cut-off"
        return ref_name(Ref(t=key[0], p=key[1])).rsplit(" ", 1)[0]

    data = {"grid": grid, "cols": cols, "rows": rows if rows_key else [], "col_label": label(cols_key),
            "row_label": label(rows_key) if rows_key else None, "yours": yours,
            "profitable": profitable, "total": total, "hold": hold, "beat": beat if hold is not None else None}
    return {"id": "nearby", "title": "Nearby settings", "status": status, "detail": detail, "data": data}


def _trade_dd(pnls, capital: float) -> float:
    path = capital + np.cumsum(pnls)
    path = np.concatenate([[capital], path])
    peak = np.maximum.accumulate(path)
    # an account can't fall by more than all of it: a reshuffle that would take it below zero is a fall of 100%
    return float(min(np.max((peak - path) / peak), 1.0) * 100)


def _trade_dds(orders: np.ndarray, capital: float) -> np.ndarray:
    """The worst fall of each row of trade results at once (one array operation instead of a Python loop per
    reshuffle, so a backtest doesn't hold up other people's pages)."""
    path = capital + np.cumsum(orders, axis=1)
    path = np.concatenate([np.full((orders.shape[0], 1), capital), path], axis=1)
    peak = np.maximum.accumulate(path, axis=1)
    return np.minimum(np.max((peak - path) / peak, axis=1), 1.0) * 100


def _path_dds(inc: np.ndarray, starts: np.ndarray, lens: np.ndarray, perms: np.ndarray, capital: float) -> np.ndarray:
    """The worst day-by-day fall of each reshuffle: every row of `perms` is an order of the trades, and each trade
    brings its own run of daily changes in account value (entry costs, each day's move, exit), so a reshuffle is the
    same days in another order of trades."""
    order_lens = lens[perms]                                         # rows × trades
    seg = np.repeat(perms.ravel(), order_lens.ravel()).reshape(perms.shape[0], -1)
    offs = np.cumsum(order_lens, axis=1) - order_lens                # where each trade starts in its row
    within = np.arange(seg.shape[1])[None, :] - np.repeat(offs.ravel(), order_lens.ravel()).reshape(seg.shape)
    return _trade_dds(inc[starts[seg] + within], capital)


def fall_text(v: float) -> str:
    """A fall from the peak as the pages write it: one decimal, and a fall that rounds to nothing is "0%"."""
    return "0%" if round(v, 1) == 0 else f"{v:.1f}%"


def check_shuffle(trades: list[dict], capital: float, who: str = "Your backtest", whose: str = "your backtest's",
                  paths: list | None = None, steps: list | None = None) -> dict:
    """Reshuffle the trades' order: how deep a fall the same trades could have had. `who` and `whose` name the trades
    in the wording (a backtest's, or the user's real trades in the journal).

    With `paths` (a backtest: each trade's day-by-day changes in account value, the open trade's too), falls are
    measured day by day from the peak, the same measure as the backtest's "Worst fall", which "yours" then equals.
    Without them (real trades, known only by their results) each trade is one step.

    With `steps` (a group of instruments, whose trades overlap), the account's day-by-day changes are reshuffled: the
    same days in another order. A reshuffle that can't reorder anything (fewer than five pieces to move) proves nothing,
    so the check is then not run rather than passed (R11C-010)."""
    pnls = np.array([t["pnl"] for t in trades], dtype=float)
    if len(pnls) < 5:
        return {"id": "shuffle", "title": "Bad-luck drawdown", "status": "skip",
                "detail": "Too few trades to reshuffle.", "data": None}
    rng = np.random.default_rng(42)  # same answer every time for the same trades
    moving = [s for s in (steps or []) if s] if steps is not None else None
    if steps is not None and len(moving) < 5:
        return {"id": "shuffle", "title": "Bad-luck drawdown", "status": "skip",
                "detail": "Too few days with a change in the account to reshuffle.", "data": None}
    if paths is not None and steps is None and len(paths) < 5:
        return {"id": "shuffle", "title": "Bad-luck drawdown", "status": "skip",
                "detail": "Too few separate trades to reshuffle: they overlap, so their order can't change.", "data": None}
    by = "trades"
    if steps is not None:
        by = "days"
        inc = np.asarray(steps, dtype=float)
        yours = _trade_dd(inc, capital)
        rows = max(1, SHUFFLE_BLOCK // max(1, len(inc)))
        dds = np.concatenate([_trade_dds(np.stack([rng.permutation(inc) for _ in range(min(rows, SHUFFLES - i))]), capital)
                              for i in range(0, SHUFFLES, rows)])
    elif paths:
        segs = [np.asarray(p, dtype=float) for p in paths]
        lens = np.array([len(p) for p in segs])
        inc = np.concatenate(segs) if segs else np.zeros(0)
        starts = np.cumsum(lens) - lens
        yours = _trade_dd(inc, capital)
        rows = max(1, SHUFFLE_BLOCK // max(1, len(inc)))
        dds = np.concatenate([_path_dds(inc, starts, lens, np.stack([rng.permutation(len(segs)) for _ in range(min(rows, SHUFFLES - i))]), capital)
                              for i in range(0, SHUFFLES, rows)])
    else:
        # in blocks of about two million numbers, so thousands of trades (a real-trade journal) never build one huge array;
        # the reshuffles come in the same order, so the answer is the same as all at once
        rows = max(1, SHUFFLE_BLOCK // len(pnls))
        dds = np.concatenate([_trade_dds(np.stack([rng.permutation(pnls) for _ in range(min(rows, SHUFFLES - i))]), capital)
                              for i in range(0, SHUFFLES, rows)])
        yours = _trade_dd(pnls, capital)
    p95, worst = float(np.percentile(dds, 95)), float(dds.max())
    what = "days" if by == "days" else "trades"
    if p95 >= 35:
        status = "fail"
        detail = (f"{who} fell {fall_text(yours)} at worst; in 95 of 100 reshuffles of the same {what} the fall was up to "
                  f"{fall_text(p95)}, 35% or more.")
    elif p95 > max(1.5 * yours, 5):
        status = "warn"
        # why it's a warning, said: the order the trades came in was kinder than most orders of them (R45A-002: "yours
        # −14.1%" beside "up to 21.8%" read as fine)
        detail = (f"{who} fell {fall_text(yours)} at worst; in 95 of 100 reshuffles the fall was up to {fall_text(p95)}, more "
                  f"than one and a half times as deep: with the same {what} in a worse order, the fall could have been much deeper.")
    else:
        status = "pass"
        detail = f"In 95 of 100 reshuffles the fall was up to {fall_text(p95)}, close to {whose} {fall_text(yours)}."
    return {"id": "shuffle", "title": "Bad-luck drawdown", "status": status, "detail": detail,
            "data": {"yours": yours, "p95": p95, "worst": worst, "runs": SHUFFLES, "daily": bool(paths) or by == "days", "by": by}}


def check_sample(n: int) -> dict:
    if n >= 30:
        status, detail = "pass", "Enough trades to judge."
    elif n >= 15:
        status, detail = "warn", "A small sample: a few lucky trades could decide the result."
    else:
        status, detail = "fail", "Too few trades to tell skill from luck."
    return {"id": "sample", "title": "Enough trades", "status": status, "detail": detail, "data": {"trades": n}}


def yearly(ret: float, years: float | None) -> float | None:
    """A return over `years` as a yearly rate, compounded; None when the test is under about a year (a rate over a shorter
    stretch says nothing) or the account was wiped out."""
    if not years or years < 0.95 or ret <= -100:
        return None
    return ((1 + ret / 100) ** (1 / years) - 1) * 100


# a yearly return under this is below what a savings account or a fixed deposit pays in most markets
LOW_YEARLY = 5.0
# trailing buying and holding by this many points is "a lot"
FAR_BEHIND = 10.0


def weak_result(ret: float, hold: float | None, years: float | None) -> bool:
    """Whether a profitable result trails buying and holding by a lot, or earns under LOW_YEARLY a year (DA-021)."""
    if ret <= 0:
        return False
    y = yearly(ret, years)
    return (hold is not None and ret - hold <= -FAR_BEHIND) or (y is not None and y < LOW_YEARLY)


def suggestions(verdict: str, strategy, days: int, max_days: int, weak: bool = False) -> list[dict]:
    out = []
    short = getattr(strategy, "side", "long") == "short"
    crosses = any(c.op in ("xa", "xb") for c in strategy.entry)
    has_trend = any(r.t in ("sma", "ema") and params(r)[0] >= 150 for c in strategy.entry for r in (c.l, c.r))
    if verdict in ("not_enough", "mixed") and days < max_days:
        out.append({"action": "longer_period", "text": "Test a longer period for more trades"})
    if verdict == "not_enough" and crosses:
        out.append({"action": "loosen_entry", "text": f"{'Sell short' if short else 'Buy'} whenever the condition holds, not only on the cross"})
    if verdict in ("luck", "mixed", "no_edge") and not has_trend:
        out.append({"action": "trend_filter", "text": "Only sell short below the 200-period average" if short else "Only buy above the 200-period average"})
    if verdict in ("luck", "mixed", "no_edge", "edge"):
        out.append({"action": "other_instrument", "text": "Test the same rules on another instrument"})
    if verdict == "edge" and not weak:        # not first in line for a result that trails buying and holding by a lot (DA-021)
        out.insert(0, {"action": "paper_trade", "text": "Paper trade it on live prices"})
    out.append({"action": "note", "text": "Write a lab note about what you learned"})
    return out[:4]


def evaluate(bars: list[dict], strategy, start: int, base: dict, lot: float = 1, cost_kind: str = "flat",
             days: int = 365, max_days: int = 3650) -> dict:
    """Run the four checks on a finished backtest (`base`, from core.backtest)."""
    ctx = Ctx(bars, intraday=strategy.tf != "1d", base_min=TF_MIN[strategy.tf])
    trades = base["trades"]
    checks = [
        check_unseen(bars, base, start, strategy.risk.capital),
        check_nearby(bars, strategy, start, lot, cost_kind, ctx, bool(trades or base.get("open_trade")),
                     base["stats"].get("buy_hold_ret")),
        check_shuffle(trades, strategy.risk.capital, paths=base.get("_paths")),
        check_sample(len(trades)),
    ]
    return decide(checks, len(trades), base["stats"]["ret"], strategy, days, max_days, base["stats"].get("buy_hold_ret"),
                  open_n=1 if base.get("open_trade") else 0, years=_years(bars, start, len(bars) - 1) or None)


def _pc(v: float) -> str:
    """A signed percentage with a real minus, as the pages write it: +24.6%, −3.1%, 0.0%."""
    s = f"{abs(v):.1f}"
    return ("" if float(s) == 0 else "+" if v > 0 else "−") + s + "%"


_VS_HOLD = re.compile(r" The strategy returned \S+ after costs, (?:about the same as|more than|less than) buying and holding over "
                      r"the same period \([^)]*\)\.")


def versus_hold(ret: float, hold: float | None) -> str:
    """The plain comparison with buying and holding, stated as a fact in every verdict."""
    if hold is None:
        return ""
    if abs(ret - hold) < 0.05:
        rel = "about the same as"
    else:
        rel = "more than" if ret > hold else "less than"
    return f" The strategy returned {_pc(ret)} after costs, {rel} buying and holding over the same period ({_pc(hold)})."


def fact_label(verdict: str, checks: list[dict], n: int, none: bool = False, open_n: int = 0, gap: float | None = None) -> str:
    """The verdict as a fact about the checks, in the library card's words (library.label): no claim about the strategy,
    no instruction."""
    run = [c for c in checks if c.get("status") != "skip"]
    passed = sum(1 for c in run if c.get("status") == "pass")
    if verdict == "not_enough":
        if n == 0 and open_n and not none:
            return f"No closed trades yet ({open_n} still open)"
        return "No trades in this period" if none or n == 0 else f"Only {n} trade{'s' if n != 1 else ''}: too few to judge"
    if verdict == "no_edge":
        return "Lost money after costs"
    if verdict == "luck":
        by = {c["id"]: c.get("status") for c in checks}
        if by.get("unseen") == "fail":
            u = next((c.get("data") for c in checks if c.get("id") == "unseen"), None) or {}
            return ("Trailed buy and hold on the unseen part of the period" if u.get("hold") is not None
                    else "Lost money on the unseen part of the period")
        if by.get("nearby") == "fail":
            return "Failed the nearby-settings check"
    if not run:
        return "No checks could be run"
    if gap is not None and gap <= -10 and verdict == "edge":
        # acc126 (LIVE22 A 026): the checks test robustness, never the strategy against buy and hold: no "passed" beside a wide shortfall
        return f"{len(run)} of 4 robustness checks run, {'all ' if passed == len(run) else ''}{passed} passed"
    if passed == 4:
        return "Passed all four checks"
    # one wording for every count, as the library card and the checks line say it (R59-011)
    return f"{len(run)} of 4 checks run · {'all ' if passed == len(run) else ''}{passed} passed"


def gap_points(gap: float) -> str:
    """acc123 (LIVE21 N-12: "30.0 points behind" in the headline and "30.1" in the card for a gap of 30.05): the gap in points, to one decimal,
    from the gap rounded to two as the library stores it, half up: the one value every line prints."""
    from decimal import ROUND_HALF_UP, Decimal
    return str(Decimal(str(round(abs(gap), 2))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def mixed_words(checks: list[dict]) -> str:
    """What the checks of a mixed result found. "Some checks pass and some don't" stood under "0 passed" (30 Dec 2026): where none of
    those run passed, that is said."""
    run = [c for c in checks if c.get("status") != "skip"]
    if any(c.get("status") == "pass" for c in run):
        return "some checks pass and some don't"
    return "none of the checks that could run passed" if run else "no check could be run"


def fact_headline(verdict: str, checks: list[dict], n: int, ret: float, hold: float | None, none: bool = False,
                  open_n: int = 0) -> str:
    """The headline of a verdict as facts (R11C-009: "Likely a real edge." over +55.8% against +173.6% for buy and hold):
    how the return after costs compares with buying and holding, then what the checks found, as the library card says it
    ("117.1 points behind buy and hold after costs; passed all 3 checks run.")."""
    lab = fact_label(verdict, checks, n, none, open_n, None if hold is None else ret - hold)
    if hold is None or none:
        return lab + "."
    gap = ret - hold
    low = lab[:1].lower() + lab[1:]
    costs = "" if "after costs" in low else " after costs"     # "…; lost money after costs." says it once (R59-008)
    if gap <= -1:
        return f"{gap_points(gap)} points behind buy and hold{costs}; {low}."
    if lab == "Lost money after costs":
        # a loss "ahead of buy and hold" read as a contradiction (LIVE10A-035): the loss leads, both returns said
        return (f"Lost money after costs ({_pc(ret)}); buying and holding lost more ({_pc(hold)})." if gap >= 1
                else f"Lost money after costs ({_pc(ret)}), within a point of buying and holding ({_pc(hold)}).")
    if gap >= 1:
        return f"{gap_points(gap)} points ahead of buy and hold{costs}; {low}."
    return f"Within a point of buy and hold{costs}; {low}."


# the headlines verdicts were stored with before they stated facts: shown again, they are worded from the verdict's own
# facts instead (R11C-009)
OLD_HEADLINES = {"Likely a real edge.", "Mixed evidence.", "Probably luck.", "Not enough evidence.", "No edge here."}


_OLD_MEMBERS = re.compile(r"\bare today's members(?: \(as of \d{4}\))?(?: \(the list as of [^)]*\))?")


def _members_then(v: dict) -> dict:
    """A stored group run's note said its stocks "are today's members (as of 2025)": true only on the day it ran. Read later
    it says they were the list's members when the test ran (R52-001)."""
    fix = lambda t: _OLD_MEMBERS.sub("were the list's members when this test ran", t) if isinstance(t, str) else t   # noqa: E731
    if not any(isinstance(t, str) and _OLD_MEMBERS.search(t) for t in [v.get("summary"), *(v.get("notes") or [])]):
        return v
    return {**v, "summary": fix(v.get("summary")), "notes": [fix(n) for n in v.get("notes") or []]}


_PASSED_OF = re.compile(r"\b([Pp])assed (\d) of the (\d) checks run")


def _tidy_headline(h):
    """A headline stored before R59 in today's words: "after costs" said once ("…behind buy and hold after costs; lost money
    after costs." read twice, R60-001), and the checks count as the library and the checks line give it ("Passed 2 of the 3
    checks run" → "3 of 4 checks run · 2 passed", R60-002)."""
    if not isinstance(h, str):
        return h
    if h.count("after costs") > 1:
        h = h.replace(" after costs; ", "; ", 1)
    return _PASSED_OF.sub(lambda m: f"{m.group(3)} of 4 checks run · {m.group(2)} passed", h)


def restated(v: dict | None, stats: dict | None) -> dict | None:
    """A stored verdict with a claim for a headline ("Likely a real edge.") given its facts instead; any other as it is,
    with its headline in today's words."""
    if isinstance(v, dict):
        v = _members_then(v)
        if _tidy_headline(v.get("headline")) != v.get("headline"):
            v = {**v, "headline": _tidy_headline(v.get("headline"))}
    if not isinstance(v, dict) or v.get("headline") not in OLD_HEADLINES:
        return v
    st = stats or {}
    n, ret = int(st.get("n") or 0), float(st.get("ret") or 0.0)
    hold = st.get("buy_hold_ret")
    return {**v, "headline": fact_headline(v.get("verdict") or "", list(v.get("checks") or []), n, ret,
                                           float(hold) if isinstance(hold, (int, float)) else None, n == 0 and abs(ret) < 1e-9)}


def _cap_percent(text: str, only_minus: bool) -> str:
    """A figure of the account's change or fall that passes 100% written as 100.0%: every percent in a bad-luck line, or
    only the losses ("−250.0%") in an unseen-data line, where a gain over 100% is real."""
    pat = r"−(\d[\d,]*(?:\.\d+)?)%" if only_minus else r"(\d[\d,]*(?:\.\d+)?)%"
    return re.sub(pat, lambda m: m.group(0).replace(m.group(1), "100.0") if float(m.group(1).replace(",", "")) > 100 else m.group(0), text)


def restate_verdict(v: dict | None, ret: float, hold: float | None, n: int) -> dict | None:
    """A stored verdict whose run showed a loss past 100% (saved before an account stopped at zero) with the account's
    figures held to 100% and the headline and summary worded from the restated return."""
    if not isinstance(v, dict):
        return v
    checks = []
    for c in v.get("checks") or []:
        d = dict(c.get("data") or {})
        if c.get("id") == "unseen":
            d = {k: max(x, -100.0) if k in ("built_ret", "unseen_ret", "unseen_own") and isinstance(x, (int, float)) else x for k, x in d.items()}
        elif c.get("id") == "shuffle":
            d = {k: min(x, 100.0) if k in ("yours", "p95", "worst") and isinstance(x, (int, float)) else x for k, x in d.items()}
        c = {**c, "data": d or c.get("data")}
        if isinstance(c.get("detail"), str) and c.get("id") in ("unseen", "shuffle"):
            c["detail"] = _cap_percent(c["detail"], only_minus=c["id"] == "unseen")
        checks.append(c)
    summary = v.get("summary")
    if isinstance(summary, str) and hold is not None:
        # the comparison is replaced where it stands: notes (with_notes) may follow it, so it isn't always the last sentence
        new = versus_hold(ret, hold)
        summary, found = _VS_HOLD.subn(lambda _: new, summary, count=1)
        summary += "" if found else new
    out = {**v, "checks": checks, "summary": summary}
    if v.get("headline") and v.get("verdict"):
        out["headline"] = fact_headline(v["verdict"], checks, n, ret, hold, n == 0 and abs(ret) < 1e-9)
    return out


def emptied_day(e: dict) -> str | None:
    """The day a run says its account emptied: its stats' day, else its "Account emptied" trade's exit."""
    st = e.get("stats") or {}
    if st.get("emptied_on"):
        return str(st["emptied_on"])[:10]
    t = next((x for x in e.get("trades") or [] if str(x.get("why") or "").lower().startswith("account emptied")), None)
    return str(t["exit_t"])[:10] if t and t.get("exit_t") else None


def legacy_emptied(e: dict) -> bool:
    """A run saved before accounts stopped at zero that says the account emptied and then lists trades opened after that
    day: its figures contradict each other and no list or comparison shows them (R29B-009, R38-001). The twin of the
    page's isLegacyEmptied (frontend/src/lib/legacyRun.ts); a stored run is read as the page reads it (restated first)."""
    e = restate_empty(e)
    day = emptied_day(e)
    return bool(day) and any(str(t.get("entry_t") or "")[:10] > day for t in e.get("trades") or [])


def restate_empty(e: dict) -> dict:
    """An experiment stored before accounts stopped at zero (R13S-001, R18-008: a notebook still showed -352.6% and "In
    your pocket" -Rs17,63,044 on Rs5,00,000) with its account held to what it had: the return at -100%, the loss at the
    capital, the worst fall at -100%, the value curve at zero from the day it first got there, the newest losing trades
    reduced by the excess (so the trades still add up to the account's change), and the verdict worded from those
    figures. `stats.shown_ret` keeps the figure it was stored with. Any other experiment comes back as it is."""
    st, costs, ser = e.get("stats") or {}, e.get("costs") or {}, e.get("series") or {}
    cap = ((e.get("strategy") or {}).get("risk") or {}).get("capital")
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)       # noqa: E731
    if not num(cap) or cap <= 0 or not num(st.get("ret")):
        return e
    equity = ser.get("equity") or []
    low = min((x for x in equity if num(x)), default=None)
    if not (st["ret"] < -100 or (num(st.get("mdd")) and st["mdd"] < -100) or (low is not None and low < 0)):
        return e
    ret, pnl = max(st["ret"], -100.0), max(st["pnl"], -cap) if num(st.get("pnl")) else -cap
    times = ser.get("t") or []
    day = next((str(t)[:10] for t, x in zip(times, equity) if num(x) and x <= 0), None) or (str(times[-1])[:10] if times else None)
    new_stats = {**st, "ret": ret, "pnl": pnl, "mdd": max(st["mdd"], -100.0) if num(st.get("mdd")) else -100.0,
                 "cagr": -100.0 if num(st.get("cagr")) else st.get("cagr"), "emptied_on": st.get("emptied_on") or day,
                 "shown_ret": st["ret"]}
    trades = [dict(t) for t in e.get("trades") or []]
    if num(st.get("pnl")) and st["pnl"] < -cap:
        write_off(trades, -cap - st["pnl"])
    net = max(costs["net_pnl"], -cap) if num(costs.get("net_pnl")) else costs.get("net_pnl")
    new_costs = {**costs, "net_pnl": net}
    if num(net):
        new_costs["gross_pnl"] = round(net + (costs.get("total") or 0.0), 2)
        if num(costs.get("kept")):
            new_costs["kept"] = max(costs["kept"], -cap)
    hold = st.get("buy_hold_ret")
    group = e.get("group")
    if isinstance(group, dict):          # each member's P&L follows the trades that were reduced
        back: dict = {}
        for old, new in zip(e.get("trades") or [], trades):
            back[old.get("symbol")] = back.get(old.get("symbol"), 0.0) + new["pnl"] - old["pnl"]
        group = {**group, "members": [{**m, "pnl": round(m["pnl"] + back.get(m.get("symbol"), 0.0), 2)} if num(m.get("pnl")) else m
                                      for m in group.get("members") or []]}
        e = {**e, "group": group}
    return {**e, "stats": new_stats, "costs": new_costs, "trades": trades,
            "series": {**ser, "equity": [max(x, 0.0) if num(x) else x for x in equity]},
            "verdict": restate_verdict(e.get("verdict"), ret, float(hold) if num(hold) else None, int(st.get("n") or 0))}


def decide(checks: list[dict], n: int, ret: float, strategy, days: int, max_days: int, hold: float | None = None,
           open_n: int = 0, years: float | None = None) -> dict:
    """The verdict from the checks, the closed-trade count and the return after costs. `hold` is buy and hold's return
    over the same period: the summary always states how the two compare. `open_n`: trades still open at the end. `years`:
    the test's length (the requested days when not given), for the yearly rates the summary gives."""
    by = {c["id"]: c["status"] for c in checks}
    # the checks of a run since bt114 are about the return above buying and holding (their data carries `hold`); an older one's, about a profit
    vs = {c["id"]: isinstance(c.get("data"), dict) and c["data"].get("hold") is not None for c in checks}
    none = n == 0 and abs(ret) < 1e-9          # not one trade, not even one still open: nothing happened to judge
    if none:
        verdict = "not_enough"
        # no claim about a return that no trade made (R11C-006: "returned 0.0% after costs, more than buying and holding")
        summary = "No trades happened in this period: the rules' conditions never held together, so the account stayed at its starting capital."
        if hold is not None:
            summary += f" Buying and holding returned {_pc(hold)} over the same period."
    elif n == 0:
        verdict = "not_enough"
        # a trade still open isn't "0 trades" (rev10a: "Only 0 trades" beside the open trade in the list)
        summary = (f"No closed trades yet ({open_n} still open): the return is the open trade's value at the last close."
                   if open_n else "No closed trades in this period.")
    elif n < 15:
        verdict = "not_enough"
        summary = (f"Only {n} trade{'s' if n != 1 else ''} in this period. That's too few to tell a real edge "
                   "from a lucky streak, whatever the return says.")
    elif ret <= 0:
        verdict = "no_edge"
        summary = "After costs, the strategy lost money over the period."
    elif by["unseen"] == "fail" or by["nearby"] == "fail":
        verdict = "luck"
        bits = []
        if by["unseen"] == "fail":
            bits.append("it trailed buying and holding on the unseen part of the period" if vs["unseen"]
                        else "it lost money on the unseen part of the period")
        if by["nearby"] == "fail":
            bits.append("most settings near yours trailed buying and holding" if vs["nearby"] else "most settings near yours lost money")
        summary = "It made money overall, but " + " and ".join(bits) + "."
    elif by["unseen"] == "pass" and by["nearby"] in ("pass", "skip") and by["shuffle"] != "fail":
        verdict = "edge"
        # only what the checks showed: a nearby-settings check that wasn't run (a group of stocks) proves nothing about
        # the settings (R6V-005)
        beat = vs["unseen"] and by["nearby"] in ("pass", "skip")
        summary = (("It made money after costs, beat buying and holding on the unseen part, and settings near yours beat it too."
                    if beat else "It made money after costs, kept making money on unseen data, and settings near yours made money too.")
                   if by["nearby"] == "pass" else
                   ("It made money after costs and beat buying and holding on the unseen part." if beat
                    else "It made money after costs and kept making money on unseen data.")
                   + " The nearby-settings check wasn't run, so this doesn't show whether the result depends on the exact settings.")
        if by["shuffle"] == "warn":
            summary += " With the trades in a worse order, the worst fall was much deeper."
    else:
        verdict = "mixed"
        summary = f"It made money after costs, but {mixed_words(checks)}."
    span = years if years else days / 365.25
    weak = weak_result(ret, hold, span)
    if not none:
        summary += versus_hold(ret, hold)
        y = yearly(ret, span) if ret > 0 else None
        if y is not None and (weak or verdict in ("edge", "mixed", "luck")):
            # the yearly rate beside buy and hold's, so +4.1% over five years is not read as a good result (DA-021)
            yh = yearly(hold, span) if hold is not None else None
            summary += f" {YEARLY_SAID} {_pc(y)}" + (f" (buying and holding: {_pc(yh)})" if yh is not None else "") + "."
            if y < LOW_YEARLY:
                summary += f" A return under {LOW_YEARLY:g}% a year is below what a savings account or fixed deposit usually pays."
    return {"verdict": verdict, "headline": fact_headline(verdict, checks, n, ret, hold, none, open_n), "summary": summary,
            "passed": sum(1 for c in checks if c["status"] == "pass"),
            "total": sum(1 for c in checks if c["status"] != "skip"),
            "checks": checks, "suggestions": suggestions(verdict, strategy, days, max_days, weak)}


def with_notes(v: dict, notes: list[str]) -> dict:
    """A verdict with facts about how its test ran that bear on the result (a rule short of history, which members of a
    group took the free slots): kept in `notes`, and each added to the summary the pages show, one line each."""
    notes = [n for n in notes if n]
    if notes:
        v["notes"] = [*(v.get("notes") or []), *notes]
        v["summary"] = " ".join([v["summary"], *notes])
    return v


def evaluate_portfolio(run, base: dict, strategy, days: int, max_days: int) -> dict:
    """The checks for a group of instruments. `run(t_from, t_to)` re-runs the portfolio on part of the period (kept for
    callers; the unseen check reads the full run's own trades, as for one instrument)."""
    times, cap = base["times"], strategy.risk.capital
    checks = []
    if len(times) > 20:
        k = int(len(times) * SPLIT)
        split = _when(times[k])
        opened = base.get("open_trades") or []
        every = [*base["trades"], *opened]
        built = [_when(t["entry_t"]) < split for t in every]
        spans = [b and (t.get("exit_t") is None or _when(t["exit_t"]) >= split) for t, b in zip(every, built)]
        series = base.get("buy_hold") or []
        # equal-weight buy and hold over the unseen part: the group's own line, prices only (no dividends are added to a group's)
        held = (series[-1] / series[k] - 1) * 100 if len(series) == len(times) and series[k] and series[-1] is not None else None
        checks.append(unseen_check(base["trades"], opened, cap, built, spans,
                                   (times[0][:4], times[k][:4], times[k][:4], times[-1][:4]), k, who="The portfolio", hold=held))
    else:
        checks.append({"id": "unseen", "title": "Unseen data", "status": "skip", "detail": "Too short a period to split.", "data": None})
    checks.append({"id": "nearby", "title": "Nearby settings", "status": "skip",
                   "detail": "Not run on a group of instruments yet: it would mean hundreds of backtests. Test the idea on one stock to see this check.",
                   "data": None})
    # a group's trades overlap (ten positions open at once), so reordering whole trades isn't possible: the stretches with
    # any position open run into one, and a reshuffle of one stretch is no reshuffle at all (R11C-010: p95 = worst = yours
    # to 15 digits). The group's own account is reshuffled instead, day by day.
    checks.append(check_shuffle(base["trades"], cap, steps=day_steps(times, base.get("equity") or [], cap)))
    checks.append(check_sample(len(base["trades"])))
    return decide(checks, len(base["trades"]), base["stats"]["ret"], strategy, days, max_days, base["stats"].get("buy_hold_ret"),
                  open_n=len(base.get("open_trades") or []), years=_span_years(times))


YEARLY_SAID = "A year at a time, that is about"


def with_yearly(v: dict | None, stats: dict | None, times: list | None) -> dict | None:
    """A stored verdict whose summary has no yearly rate (saved before DA-021) with it, worded as `decide` words it now, from
    the run's own return, buy and hold's and the span of its series (LIVE10B-031: v2 said "193.9 points behind buy and hold"
    and nothing a year at a time, where v1 said "about +2.5% a year (buying and holding: +7.8%)"). Any other as it is."""
    if not isinstance(v, dict) or not isinstance(v.get("summary"), str) or YEARLY_SAID in v["summary"]:
        return v
    st = stats or {}
    ret, hold = st.get("ret"), st.get("buy_hold_ret")
    if not isinstance(ret, (int, float)) or ret <= 0:
        return v
    hold = float(hold) if isinstance(hold, (int, float)) else None
    span = _span_years(list(times or []))
    y = yearly(float(ret), span)
    if y is None or not (weak_result(float(ret), hold, span) or v.get("verdict") in ("edge", "mixed", "luck")):
        return v
    yh = yearly(hold, span) if hold is not None else None
    add = f" {YEARLY_SAID} {_pc(y)}" + (f" (buying and holding: {_pc(yh)})" if yh is not None else "") + "."
    if y < LOW_YEARLY:
        add += f" A return under {LOW_YEARLY:g}% a year is below what a savings account or fixed deposit usually pays."
    return {**v, "summary": v["summary"].rstrip() + add}


def _span_years(times: list[str]) -> float | None:
    """The years between the first and last time of a run, or None."""
    try:
        return max((_when(times[-1]) - _when(times[0])).days / 365.25, 1 / 365.25)
    except (IndexError, ValueError, TypeError):
        return None


def day_steps(times: list[str], equity: list, capital: float) -> list[float]:
    """Each trading day's change in the account's value, from its value at the day's last candle: what the group's
    bad-luck check reshuffles."""
    last: dict[str, float] = {}
    for t, v in zip(times, equity):
        if v is not None:
            last[str(t)[:10]] = float(v)
    values = [capital, *(last[d] for d in sorted(last))]
    return [b - a for a, b in zip(values, values[1:])]


def _when(t: str):
    from datetime import datetime
    return datetime.fromisoformat(str(t))
