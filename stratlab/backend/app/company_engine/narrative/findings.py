"""E: the findings page's 5-7 one-line findings (company plan section 4, page 1): each a fact with its figure and, where the peers have
one, the peers' median beside it ("Sales grew 14.2% a year over ten years; the peer median is 9.1%"). Facts, never a judgement: no
"strong", "weak", "better" or "cheap" (gates/advice), and nothing joined into a story. A finding whose figures the model does not hold is
left out; the order is fixed (growth, margin, returns, cash, debt, ownership, the latest quarter)."""
from __future__ import annotations

from ... import half_years
from . import headlines as H
from .headlines import Grew, Made, Ref, _below

MOST = 7


def _with_peer(own: list, metric: str, model) -> list:
    """The finding's words with "; the peer median is <median>" when the peers' median of the same measure prints a value."""
    from ..docs import refs as R
    if R.usable(model, f"co:peers:{metric}"):
        return own + ["; the peer median is ", Ref(f"co:peers:{metric}")]
    return own


def items(model, lender: bool = False) -> list[dict]:
    """[{"key", "text": spans}] in their fixed order, at most MOST."""
    sym = model.header.symbol
    years = [y.label for y in model.statements.years]
    Y = years[-1] if years else ""
    qs = [q.label for q in model.quarterly.quarters]
    Q = qs[-1] if qs else ""
    holds = [model.ownership.quarters[-1]] if model.ownership.quarters else []
    from ..docs.refs import holding_label
    HQ = holding_label(holds[0].period_end) if holds else ""
    cands = [
        ("growth", [_with_peer([Grew("Sales", f"co:{sym}:sales_cagr_10y"), " a year over ten years"], "sales_cagr_10y", model),
                    _with_peer([Grew("Sales", f"co:{sym}:sales_cagr_5y"), " a year over five years"], "sales_cagr_5y", model),
                    [Grew("Sales", f"co:{sym}:sales_cagr_3y"), " a year over three years"]]),
        ("profit", [[Grew("Net profit", f"co:{sym}:profit_cagr_5y"), " a year over five years"],
                    [Grew("Net profit", f"co:{sym}:profit_cagr_3y"), " a year over three years"]]),
        ("margin", [] if lender else [_with_peer(["The EBITDA margin was ", Ref(f"co:{sym}:ebitda_margin"), " in the year to ", Y],
                                                 "ebitda_margin", model)]),
        ("returns", [_with_peer(["Return on equity was ", Ref(f"co:{sym}:roe"), " in the year to ", Y], "roe", model)] if lender else
                    [_with_peer(["Return on capital employed was ", Ref(f"co:{sym}:roce"), " in the year to ", Y], "roce", model),
                     _with_peer(["Return on equity was ", Ref(f"co:{sym}:roe"), " in the year to ", Y], "roe", model)]),
        ("cash", [] if lender else [None if _below(model, f"co:{sym}:cfo_to_profit_5y") else          # ov r1 ("-48.9% of net profit"): then the two amounts too
                                    ["Cash from operations was ", Ref(f"co:{sym}:cfo_to_profit_5y"),
                                     (" of" if (model.ratios.values.get("cfo_to_profit_5y") is not None
                                                and model.ratios.values["cfo_to_profit_5y"].unit == "%") else "") + " net profit over five years"],
                                    # rel247: with a loss in the years (the ratio is n.m.), the two amounts
                                    ["Cash from operations was ", Ref("sum:cfo@5y"), Made(" against a net profit of ", "sum:profit@5y",
                                                                                          " against a net loss of "), " over five years"]]),
        ("debt", [] if lender else [_with_peer(["Debt was ", Ref(f"co:{sym}:debt_equity"), " equity at the end of ", Y], "debt_equity", model)]),
        ("holding", [["Promoters held ", Ref(f"hold:{HQ}@promoter"), " of the shares in ", HQ]] if HQ else []),
        ("quarter", [["Sales in ", half_years.the(model.quarterly.months, Q), " were ", Ref(f"q:sales@{Q}"), ", ", Ref(f"q:sales_yoy@{Q}"), " on a year before"]]
                    if Q else []),
    ]
    out = []
    for key, wordings in cands:
        got = H.first(model, *wordings) if wordings else None
        if got:
            out.append({"key": key, "text": got})
    return out[:MOST]
