"""cdeck3b: fixtures for "What most investors miss" (company plan sections 5 and 8, phase 3): the families' baselines, a related-party
piece in the shape builder A's figures/rpt.py is asked for, and GENSOL's frozen filed history for the recall test.

GENSOL's history is a hand-built frozen capture of what the company filed between February and April 2025 (pledged promoter shares invoked
by lenders, two rating agencies moving its debt to default grade, a delay in servicing debt filed, two independent directors resigning),
in the shapes the stored pieces and readers have: the kept announcements (figures/kept.filing_piece), the kept insider rows of the
invocations (kept.trade_piece) and the rating filings in the exchange's summary form that builder A's figures/ratings.py reads. The dates are to the month of the
public record; titles, links and agencies' symbols follow the exchange's and agencies' forms but were written by hand for the test, not
read from the filings. Replace this with a read-only capture once builder A's rating, pledge and resignation readers run (the capture
route's `kept` and `ratings` parts).

Baselines here are made-up family figures for the tests and the page review only (never shipped): n, median, p10 and p90 per measure."""
from __future__ import annotations

import copy

from app.company_engine.figures import kept

GENSOL_AS_OF = "2026-12-14"
BSE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"


def gensol_announcements() -> list[dict]:
    """The announcements, in the exchange's summary form (filings.normalise's shape) that builder A's readers read."""
    def item(i, at, cat, label, sev, subject, text):
        return {"id": f"g{i}", "at": at, "category": cat, "label": label, "severity": sev, "subject": subject, "text": text,
                "url": f"{BSE}gensol-2025-{i}.pdf"}
    return [item(1, "2025-02-24T18:10", "pledge", "Promoter pledge or encumbrance", "red",
                 "Disclosure of invocation of pledged shares of the promoter under Regulation 31 of SAST",
                 "The lender has invoked the pledge on equity shares of the Company held by the promoter."),
            item(2, "2025-03-03T21:05", "rating_down", "Credit rating downgraded", "red", "Credit Rating- Revision",
                 "CARE Ratings has revised the rating of long term bank facilities from CARE BB+; Stable to CARE D."),
            item(3, "2025-03-04T19:40", "rating_down", "Credit rating downgraded", "red", "Credit Rating- Revision",
                 "ICRA has downgraded the long-term rating of the term loans of the Company to [ICRA]D from [ICRA]BB+."),
            item(4, "2025-03-05T20:15", "default", "Default or delayed payment", "red",
                 "Disclosure of delay in servicing of debt to lenders under Regulation 30",
                 "The Company has informed the Exchange of a delay in the payment of interest and principal to its lenders."),
            item(5, "2025-03-12T17:30", "pledge", "Promoter pledge or encumbrance", "red",
                 "Disclosure of invocation of pledged shares of the promoter group by lenders",
                 "The lenders have invoked the pledge on equity shares of the Company held by the promoter group."),
            item(6, "2025-04-12T16:00", "kmp_resign", "Director or key officer resigned", "amber", "Resignation of Independent Director",
                 "An Independent Director of the Company has tendered resignation."),
            item(7, "2025-04-16T18:20", "kmp_resign", "Director or key officer resigned", "amber", "Resignation of Independent Director",
                 "An Independent Director of the Company has tendered resignation.")]


def gensol_insider_rows() -> list[dict]:
    def row(i, day, who):
        return {"id": f"gi{i}", "kind": "insider", "symbol": "GENSOL", "date": day, "filed": day, "who": who, "relation": "promoter",
                "side": "invoked", "mode": "pledge", "qty": 1e6, "price": None, "value": None, "pct_after": None, "url": f"{BSE}gensol-pit-{i}.pdf"}
    return [row(1, "2025-02-21", "Promoter One"), row(2, "2025-03-10", "Promoter Two")]


def gensol_history_inputs(inp: dict) -> dict:
    """GENSOL's golden inputs with its frozen filed history kept, as the deep dive's own reads keep them (three years of announcements,
    two years of insider rows)."""
    out = copy.deepcopy(inp)
    out["kept"] = {**(out.get("kept") or {}), "filings": kept.filing_piece(None, gensol_announcements(), 1100, GENSOL_AS_OF),
                   "trades": kept.trade_piece(None, gensol_insider_rows(), 760, GENSOL_AS_OF)}
    return out


def with_ratings(model, ratings: list):
    return model.model_copy(update={"ratings": list(ratings)})


def gensol_built(audience: str = "admin"):
    """GENSOL built whole from its golden inputs and frozen history through every reader (builder A's rating, exits and pledge readers
    included): (Built, the deck's DocSpec for `audience`)."""
    from app.company_engine import serve
    from app.company_engine.docs import deck
    from app.company_engine.model import build as MB
    from tests.company_engine import cdeck1a_fixtures as FX
    b = serve.build("IN", "GENSOL", built_at=BUILT_AT, inputs=gensol_history_inputs(FX.golden("gensoleng")), readers=MB.Readers())
    return b, deck.build(b.model, audience=audience)


def family_baseline(measures: dict[str, tuple], end: str = "2026-03-31", end_label: str = "Mar 2026", n: int = 12) -> dict:
    """A family's made-up baseline entry: {measure: (median, p10, p90)}."""
    return {"measures": {k: {"measure": k, "median": v[0], "p10": v[1], "p90": v[2], "n": n, "end": end, "end_label": end_label,
                             "members": [], "source": "page"} for k, v in measures.items()}, "members": n, "built_at": "2026-12-10T00:00"}


TYPICAL = {"cfo_to_profit_5y": (95.0, 55.0, 140.0), "receivable_days_change_3y": (2.0, -12.0, 14.0), "inventory_days_change_3y": (3.0, -15.0, 18.0),
           "other_income_share_5y": (9.0, 3.0, 22.0), "tax_rate_5y": (25.0, 17.0, 29.0), "cwip_share": (8.0, 2.0, 24.0),
           "share_count_growth_5y": (0.5, 0.0, 2.5)}


def baselines(family: str, n: int = 12, **over) -> dict:
    return {"families": {family: family_baseline({**TYPICAL, **over}, n=n)}}


def baselines_for(slug: str) -> dict:
    from tests.company_engine import cdeck1a_fixtures as FX
    return baselines(FX.companies()[slug].get("family") or "")


def rpt_halves(total=(100.0, 130.0, 170.0, 220.0), sales=(1000.0, 1050.0, 1100.0, 1150.0), loans: float = 300.0, net_worth: float = 1500.0) -> dict:
    """A related-party piece in the shape asked of builder A's figures/rpt.py: half-years oldest first, amounts in ₹ crore."""
    ends = [("Mar 2025", "2025-03-31"), ("Sep 2025", "2025-09-30"), ("Mar 2026", "2026-03-31"), ("Sep 2026", "2026-09-30")]
    return {"halves": [{"label": lab, "end": e, "total": t, "sales": s, "loans": loans, "net_worth": net_worth, "url": f"https://x/rpt-{e}.xml",
                        "filed": e} for (lab, e), t, s in zip(ends, total, sales)]}


# ---------- made-up companies through the whole model build (cdeck1a's twelve-year page, changed line by line) ----------
BUILT_AT = "2026-12-16T00:00:00+00:00"


def example(page_change=None, standalone_change=None, inputs_change=None, family_industry=("Healthcare Services", "Hospital")):
    """The model of cdeck1a's made-up hospital company (12 years on both bases), its page changed first (`page_change(page)` edits the
    Screener tables in place, `standalone_change` the standalone page's), its capture after (`inputs_change(inputs)`)."""
    from app.company_engine.figures import keep
    from app.company_engine.model import build as MB
    from tests.company_engine import cdeck1a_fixtures as FX1
    page = FX1.screener_page()
    other = FX1.screener_page(scale=0.5, basis="standalone")
    if page_change:
        page_change(page)
    if standalone_change:
        standalone_change(other)
    piece = keep.piece_of(page, "IN", "EXAMPLE", other, kept_at="2026-12-10T10:00+00:00")
    inp = FX1.capture(long_piece=piece, industry=family_industry)
    if inputs_change:
        inputs_change(inp)
    return MB.build(inp, BUILT_AT, MB.Readers())


def set_row(page: dict, table: str, row: str, values: list) -> None:
    """Replace the last len(values) years of a row (the latest year last)."""
    xs = page[table]["rows"][row]
    n = len(page[table]["cols"]) - (1 if page[table]["cols"][-1] == "TTM" else 0)
    for i, v in enumerate(values):
        xs[n - len(values) + i] = v
