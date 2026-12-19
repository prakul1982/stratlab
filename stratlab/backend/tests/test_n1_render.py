"""Lane n1-render: rendered-output completeness, text sanitising and last cuts, from the outside review of the live R33 decks. Each fix is
generic (every sector, India and the US) and checked on theme_plan's own slides where it shows on them.
1. The appendix's "Who is in each layer's calculations" names every company: a layer's row taller than a page goes on in "(continued)"
   rows, so no roll page is an empty table and no layer is dropped (Retail p.41, Real Estate p.36).
2. The completeness gate on the finished pages: a table page with no data row, a page with nothing on it, a run of "(k of n)" pages with a
   gap, a heading's count the rows don't make and a row printed twice fail the layout or reconcile item and are logged.
3. Names lose filing tokens ("Diodes Inc /del/"), double spaces and trailing commas; unfilled tokens in any slide text fail the prose item.
4. A findings card of one long sentence ends on a whole clause, never "…".
5. "Capital for each unit of revenue differs more than threefold": each layer's figure, the ratio and the threshold are on the page.
6. "buy", "sell", "accumulate" are advice only as a recommendation; a company buying its inputs is a fact.
7. With no dated update, the findings say so in one line that never gives way.
Synthetic themes only: no real company's name or figure."""
import copy
import logging
import re

from tests.synth_structures_r27class import _rows, build
from app.deckkit import text as deckkit_text  # noqa: E402  (rm199: moved out of the v1 deck modules)


# ---------- 1. the appendix roll names every company, over as many rows as it takes ----------
def retail_like(n_in=40, n_other=22, n_vague=9):
    """Three layers, each with a long list in its calculations and companies left out for two reasons (the live Retail deck's shape)."""
    def layer(pfx, label):
        return (f"{label} retailers", f"{label}.",
                _rows(pfx + "R", n_in, f"{label} Consolidated Stores", "runs retail stores selling goods to shoppers", "Retailing", "retail")
                + _rows(pfx + "T", n_other, f"{label} Software Licensing", "sells subscriptions for its own software", "Software Products", "software")
                + _rows(pfx + "V", n_vague, f"{label} Diversified Group", "a diversified group", "Retailing", ""))
    t = build("US", "Consumer retail", [layer("A", "Off-price"), layer("B", "Online"), layer("C", "Specialty")], [])
    m = t["map"]
    for x in m["value_chain"]:
        for c in x["companies"]:
            k = c["ticker"][1]
            c.update(model={"R": "retail", "T": "software"}.get(k, ""), model_confidence="high" if k in "RT" else "")
            c["model_out"] = {"T": "other", "V": "unknown"}.get(k, c.get("model_out"))
            if not c["model_out"]:
                c.pop("model_out")
    return t["region"], m, t["facts"]




# ---------- 6. advice words as advice only ----------
def test_buy_and_sell_are_advice_only_as_a_recommendation():
    for t in ("They earn mainly from turning metal they buy into pipes and tubes.", "It buys scrap and sells billets.",
              "It uses cash to buy raw materials.", "Accumulated losses exceed its equity.", "A sell-off hit the sector in March.",
              "The company sells steel and buys back shares through buybacks.", "Power generators sell electricity to the grid.",
              "It may sell the plant, its filing says."):
        assert deckkit_text.prose_flag(t) is None, t
    for t in ("Investors should sell the shares.", "Buy now.", "Analysts rate it a buy.", "Buy the stock on dips.", "Accumulate on dips.",
              "It is a strong buy.", "Time to sell."):
        assert (deckkit_text.prose_flag(t) or "").startswith("advice"), t

