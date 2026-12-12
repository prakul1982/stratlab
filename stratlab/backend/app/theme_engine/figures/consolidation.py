"""B: a parent and its listed subsidiary netted (F6; plan 3.3: theme_data same_company, consolidated_in, holding_across, parents_of).

When both are counted members, the parent's consolidated revenue already holds the subsidiary's: the subsidiary's revenue is left out of a
sum that holds the parent (same layer), or taken out of the parent's in a sum that does not hold the subsidiary (another layer); a parent's
market value holds its stake in the subsidiary: the stake (pct x the subsidiary's value) is taken out of the parent's in any sum holding both.
Input: Company.parent {symbol, pct} as membership states it (the v1 bridge reads theme_data.parents_of's result into it)."""
from __future__ import annotations

from ..contracts import Company


def links(companies: dict[str, Company], counted: set[str]) -> dict[str, dict]:
    """{subsidiary: {"parent", "pct"}} for each counted member whose parent is counted too."""
    out = {}
    for s, c in companies.items():
        p = c.parent
        if s in counted and p is not None and p.symbol in counted and p.symbol != s:
            out[s] = {"parent": p.symbol, "pct": p.pct}
    return out


def netted(values: dict[str, float], key: str, link: dict[str, dict], everyone: dict[str, float] | None = None) -> tuple[dict[str, float], list[dict]]:
    """The values of one sum's members, netted (`key` "revenue" or "cap"), and what was netted ([{symbol, parent, how}]). `values` is only the
    sum's members; `everyone` the same figure of every counted member (a subsidiary counted in another sum)."""
    out, notes = dict(values), []
    for sub, l in link.items():
        par = l["parent"]
        if key == "revenue":
            if sub in out and par in out:
                notes.append({"symbol": sub, "parent": par, "how": "in its parent's consolidated revenue; left out"})
                out.pop(sub)
            elif par in out and sub not in out and (everyone or {}).get(sub) is not None:
                # the subsidiary is counted in another sum: its revenue taken out of the parent's here
                less = everyone[sub]
                out[par] = max(0.0, out[par] - less)
                notes.append({"symbol": sub, "parent": par, "how": f"its revenue {less:g} taken out of its parent's"})
        elif key == "cap" and sub in out and par in out and l.get("pct"):
            stake = out[sub] * float(l["pct"]) / 100
            out[par] = max(0.0, out[par] - stake)
            notes.append({"symbol": sub, "parent": par, "how": f"its parent's {l['pct']:g}% stake ({stake:g}) taken out of the parent's value"})
    return out, notes
