"""One rule for a holder class that jumps in a single quarter (invest236): ICICI Bank's foreign holders "fell" from 43.9% to 34.5% and its public
holders "rose" from 9.1% to 25.4% between two shareholding patterns, with no word on the page. That is how a large holder counted under another
class in the filing shows (there, the bank holding the shares behind the company's depositary receipts), not buying and selling of that size.

It is said only when the pattern's own figures support it, and as likely, never as a fact:
- the public (or "others") moved by JUMP points or more in one quarter, against the institutions' classes together moving the other way by as much;
- the promoters' share stood still (a promoter's sale is a sale);
- the move is out of line with every other quarter's of that class;
- the number of shareholders hardly changed (people buying or selling that much of a company move it), and it is known.
A block sold by foreign funds to domestic ones is a trade and is never called a move between classes here.

Used by the company page's "Who owns it" and its AI read (intel/company), the shareholding history (company_tables) and the company deck's
ownership page (company_engine/docs/sections/market), so all say the same. India only: US companies file no pattern by class."""
from __future__ import annotations

JUMP = 5.0                   # points in one quarter
OFFSET = 0.8                 # the other classes' opposite move, as a share of the jump
STILL = 1.0                  # the promoters' share moved less than this
STEADY = 0.5                 # every other quarter's move of the class is under this share of the jump
SAME_COUNT = 0.10            # the number of shareholders changed by less than this
NAMES = {"fiis": "foreign institutions (FIIs)", "diis": "domestic institutions (DIIs)", "public": "the public", "others": "others", "government": "the government"}


def _move(qs: list[dict], i: int, k: str) -> float | None:
    a, b = qs[i - 1].get(k), qs[i].get(k)
    return None if a is None or b is None else b - a


def jump(quarters: list[dict]) -> dict | None:
    """The latest likely move between classes in `quarters` (company_tables.holding_quarters' rows, oldest first), or None: {"quarter", "before",
    "cls", "frm", "to", "points", "against": [(class, points)], "holders": (before, after)}."""
    qs = [q for q in quarters or [] if isinstance(q, dict)]
    for i in range(len(qs) - 1, 0, -1):
        was, now = qs[i - 1], qs[i]
        n0, n1 = was.get("shareholders"), now.get("shareholders")
        if not n0 or not n1 or abs(n1 / n0 - 1) >= SAME_COUNT:
            continue
        if abs((now.get("promoters") or 0) - (was.get("promoters") or 0)) >= STILL:
            continue
        for k in ("public", "others"):
            d = _move(qs, i, k)
            if d is None or abs(d) < JUMP:
                continue
            rest = [m for j in range(1, len(qs)) if j != i and (m := _move(qs, j, k)) is not None]
            if not rest or any(abs(m) >= STEADY * abs(d) for m in rest):
                continue
            other = [(c, m) for c in ("fiis", "diis") if (m := _move(qs, i, c)) is not None and m * d < 0]
            if abs(sum(m for _c, m in other)) < OFFSET * abs(d):
                continue
            return {"quarter": now.get("quarter"), "before": was.get("quarter"), "cls": k, "frm": was[k], "to": now[k], "points": d,
                    "against": sorted((x for x in other if abs(x[1]) >= STILL), key=lambda x: -abs(x[1])), "holders": (n0, n1)}
    return None


def deck_note(quarters: list[dict]) -> str:
    """The same said under the deck's chart, which has the figures itself; "" without a jump."""
    j = jump(quarters)
    if not j:
        return ""
    return (f"The jump of {NAMES[j['cls']]} in {j['quarter']}, with hardly a change in the number of shareholders, is likely a large holder counted "
            "under another class in the filing, not trading of that size.")


def note(quarters: list[dict]) -> str | None:
    """The jump in the page's words, or None."""
    j = jump(quarters)
    if not j:
        return None
    up = j["points"] > 0
    against = " and ".join(f"{NAMES[c]} {'fell' if m < 0 else 'rose'} {abs(m):.1f} points" for c, m in j["against"])
    return (f"Between {j['before']} and {j['quarter']} the share held by {NAMES[j['cls']]} {'rose' if up else 'fell'} from {j['frm']:.1f}% to {j['to']:.1f}% while "
            f"{against}, yet the number of shareholders hardly changed. This is likely a large holder counted under another class in the company's filing "
            "(for example the bank that holds the shares behind its depositary receipts), not buying or selling of that size.")
