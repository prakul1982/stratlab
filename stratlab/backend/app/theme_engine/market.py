"""deck241: the share prices two pages of the analysis deck draw (the past year of every company against the index; one company's price over
its profit), read when a deck is made from what the server already keeps. Nothing here reads an outside source:

- the past year's changes: the heatmap's stored daily rows (app/heatmap.load: each company's change over a day, a week, ... a year, kept by
  the daily run after each close) and the index's own row beside them, else the index closes the breadth run stores;
- a company's closes: the month ends and the last days the company pages keep (company_engine/figures/kept.CLOSES_KIND), else the daily
  candles kept in this process (deckkit.market.bars_from_cache).

They are attached to a copy of the model (PricedModel.market) that lives for the one document; the kept model, its key and its gates are
untouched. Whatever is missing is left out, and the page that needed it falls back to the page the deck had before. Never raises."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .contracts import ThemeModel

RET_1Y, INDEX_1Y = 6, 5            # the year's place in the heatmap's rows (heatmap.load: [close, 1d, 1w, 1m, 3m, ytd, 1y, ...]; the index's starts at 1d)
_FUND = re.compile(r"^(\S+) \(an? ([^)]+)\)$")
NEAR = 0.35                        # a kept line whose last close is further than this from the model's own close is another line (a split, a wrong symbol)


class PricedModel(ThemeModel):
    """A theme model with the kept prices beside it, for one document."""
    market: dict = {}


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf") else None


def index_year(region: str, index: dict) -> dict:
    """{"name", "ret"}: the region's broad index and its past year, from the kept rows; {} when not kept."""
    from .. import breadth
    from ..intel import theme_prices, theme_routes
    g = theme_routes.BENCH_GROUP.get(region)
    if not g:
        return {}
    grp = breadth.GROUPS[g]
    name = grp.get("index_name") or grp["index"]
    if got := _FUND.match(name):                       # "SPY (an S&P 500 fund)" within a sentence: "the S&P 500 fund SPY"
        name = f"{got[2]} {got[1]}"
    row = index.get(g) if isinstance(index, dict) else None
    v = _num(row[INDEX_1Y]) if isinstance(row, list) and len(row) > INDEX_1Y else None
    if v is None:
        _own, bars = theme_routes.stored_bench(region)
        pairs = [(date.fromisoformat(str(b["t"])[:10]), float(b["c"])) for b in bars]
        v = theme_prices.change(pairs, 12) if pairs else None
    return {"name": name, "ret": v} if v is not None else {}


def closes(region: str, sym: str) -> list[tuple[str, float]]:
    """A company's kept closes, oldest first: month ends, then the days since the last of them. [] when none are kept."""
    from ..company_engine.figures import kept
    piece = None
    try:
        piece = kept.stored(kept.CLOSES_KIND, region, sym)
    except Exception as e:
        print("deck prices: kept closes not read:", region, sym, type(e).__name__, str(e)[:80])
    out = {str(d)[:10]: v for d, c in (piece or {}).get("rows") or [] if (v := _num(c)) and v > 0}
    out.update({str(d)[:10]: v for d, c in (piece or {}).get("daily") or [] if (v := _num(c)) and v > 0})
    if not out:
        from ..deckkit import market as kit
        bars = kit.bars_from_cache(sym, region) or []
        out = {str(b.get("t"))[:10]: v for b in bars if isinstance(b, dict) and (v := _num(b.get("c"))) and v > 0}
    good = []
    for d, v in sorted(out.items()):
        try:
            date.fromisoformat(d)
        except ValueError:
            continue
        good.append((d, v))
    return good


def read(region: str, counted: list[str], drawn: list[str]) -> dict:
    """{"day", "ret": {symbol: %}, "bench": {"name", "ret"}, "px": {symbol: [(day, close)]}} for the `counted` companies and the lines of the
    `drawn`, whatever of it is kept."""
    out: dict[str, Any] = {"day": None, "ret": {}, "bench": {}, "px": {}}
    try:
        from ..intel import theme_routes
        rows, day, index = theme_routes.daily_rows(region)
        for s in counted:
            r = rows.get(s)
            v = _num(r[RET_1Y]) if isinstance(r, list) and len(r) > RET_1Y else None
            if v is not None:
                out["ret"][s] = v
        out["day"] = str(day)[:10] if day else None
        out["bench"] = index_year(region, index)
    except Exception as e:
        print("deck prices: the past year not read:", type(e).__name__, str(e)[:100])
    for s in drawn:
        try:
            if got := closes(region, s):
                out["px"][s] = got
        except Exception as e:
            print("deck prices: closes not read:", region, s, type(e).__name__, str(e)[:80])
    return out


def attach(model: ThemeModel, prices: dict | None) -> ThemeModel:
    """The model with the prices beside it; the model as it is when nothing usable is kept."""
    from .docs import derived
    p = dict(prices or {})
    px = {}
    for s, line in (p.get("px") or {}).items():
        own = derived.fig(model, s, "close")
        last = line[-1][1] if line else None
        if last and (own is None or abs(last / own - 1) <= NEAR):
            px[s] = [(str(d)[:10], float(v)) for d, v in line]
    p["px"] = px
    if not p.get("ret") and not px:
        return model
    return PricedModel(**{k: getattr(model, k) for k in type(model).model_fields}, market=p)


def priced(model: ThemeModel, reader=read) -> ThemeModel:
    """The model with what the server keeps of its companies' prices (the documents' own call); the model itself on any error."""
    try:
        from .docs.sections.base import by_revenue, counted_members, ctx_for, largest_companies
        from .docs.sections.depth import PROFILE_MAX
        ctx = ctx_for(model, "analysis")
        counted = counted_members(ctx)
        lead = largest_companies(ctx, PROFILE_MAX)
        lead += [s for s in by_revenue(ctx, counted) if s not in lead][:PROFILE_MAX]
        return attach(model, reader(model.header.region, counted, lead))
    except Exception as e:
        from .. import engine_watch                # the deck is drawn without its price pages: said, for the pages are missed by who reads it
        engine_watch.crashed("theme", model.header.region, model.header.theme_id, model.header.name, e, part="price pages")
        return model
