"""B: a parent and its listed subsidiary netted (F6; plan 3.3: theme_data same_company, consolidated_in, holding_across, parents_of).

When both are counted members, the parent's consolidated revenue already holds the subsidiary's: the subsidiary's revenue is left out of a
sum that holds the parent (same layer), or taken out of the parent's in a sum that does not hold the subsidiary (another layer); a parent's
market value holds its stake in the subsidiary: the stake (pct x the subsidiary's value) is taken out of the parent's in any sum holding both.
Input: Company.parent {symbol, pct} as membership states it (the v1 bridge reads theme_data.parents_of's result into it)."""
from __future__ import annotations

import re

from ..contracts import Company


SAME_MIN = 5.0          # revenue (crore, million) under which two companies' figures meet by chance


def _twins(companies: dict[str, Company], counted: set[str], figs: dict) -> dict[str, dict]:
    """ov r1 (Restaurants: "Restaurant Brands International" and its limited partnership, $9.4 bn each; Plains All American and Plains GP, $44.3 bn; Citius and
    Citius Oncology): two counted members whose names start with one word and whose latest year's revenue is the same filed figure are one business's accounts
    filed twice, the holder's and the held's: its revenue is in a sum once, under the one with the larger market value."""
    groups: dict = {}
    for s in sorted(counted):
        rev = (figs[s].figures.get("revenue") if figs.get(s) else None)
        word = next(iter(re.findall(r"[a-z0-9]+", companies[s].name.lower())), "") if s in companies else ""
        if word and rev is not None and rev.usable() and (rev.value or 0) >= SAME_MIN and rev.value != round(rev.value, -1):
            groups.setdefault((word, str(rev.period or ""), rev.value), []).append(s)
    out = {}
    for syms in groups.values():
        cap = lambda s: (v.value or 0) if (v := figs[s].figures.get("cap")) is not None and v.usable() else 0          # noqa: E731
        keep = max(syms, key=lambda s: (cap(s), s))
        out.update({s: {"parent": keep, "pct": None, "same": True} for s in syms if s != keep})
    return out


SAME_SAYS = "the accounts stored for it are those of"
ONE_REVENUE = 100.0     # revenue (crore, million) from which two companies' equal to the last digit are no chance
NET_NEAR = 3.0          # points of net margin between a holder's accounts and its operating partnership's
NEAR = 0.005            # two registrants' one set of accounts, each turned into dollars at its own filing's rate


def same_accounts(counted: set[str], figs: dict, companies: dict[str, Company] | None = None) -> dict[str, str]:
    """ov r1 (Oil and gas: TC Energy and its wholly owned TransCanada PipeLines, $10.7 bn and a 70.9% margin each; Electric utilities: Eversource,
    Connecticut Light & Power and NSTAR Electric, $13.5 bn each): {the one left out: the one kept} for counted members with one set of accounts,
    the holder's: the same year, revenue, EBITDA margin and net margin. Kept: the one with the larger market value. Two revenues a hair apart
    (one filing turned into dollars twice) count as one only where one of the two has no market value, the held company's sign. With `companies`, the
    holder and the held that file one revenue under one name as well (_twins)."""
    def val(s, k):
        v = figs[s].figures.get(k)
        return v.value if v is not None and v.usable() else None
    groups: dict = {}
    for s in sorted(counted):
        if figs.get(s) and (val(s, "revenue") or 0) >= SAME_MIN and val(s, "ebitda") is not None and val(s, "net"):
            groups.setdefault((str(figs[s].figures["revenue"].period or ""), val(s, "ebitda"), val(s, "net")), []).append(s)
    out: dict[str, str] = {}
    for syms in groups.values():
        kept: list[str] = []
        for s in sorted(syms, key=lambda s: (-(val(s, "cap") or 0), s)):
            rev = val(s, "revenue")
            same = next((k for k in kept if (kr := val(k, "revenue")) == rev or (val(s, "cap") is None and abs(kr - rev) <= NEAR * kr)), None)
            if same:
                out[s] = same
            else:
                kept.append(s)
    # ov r1 (US REITs: Vivmark Residential and ERP Operating Ltd Partnership, $3,093.96 m each, two names and net margins 0.9 points apart, the holder's
    # after the others' part): one very revenue to the last digit in one year, and one of the two with no market value, is one business's accounts
    twice: dict = {}
    for s in sorted(counted):
        rev = val(s, "revenue") if figs.get(s) else None
        if s not in out and rev is not None and rev >= ONE_REVENUE and rev != round(rev, -1):
            twice.setdefault((str(figs[s].figures["revenue"].period or ""), rev), []).append(s)
    for syms in twice.values():
        held = [s for s in syms if val(s, "cap") is None]
        if len(syms) > 1 and len(held) == len(syms) - 1:
            top = next(s for s in syms if s not in held)
            out.update({s: top for s in held if abs((val(s, "net") or 0) - (val(top, "net") or 0)) <= NET_NEAR})
    # ov r28 (US Restaurants: Restaurant Brands and its partnership, whose revenue was in the total once and in the profit pool, the margins together and the
    # medians twice: "Franchisors, $64.0 bn" on one page and $55.5 bn on the next): one business's accounts filed twice are one company in every measure
    rest = _twins(companies or {}, {s for s in counted if s not in out}, figs)
    out.update({s: l["parent"] for s, l in rest.items()})
    return out


def links(companies: dict[str, Company], counted: set[str], figs: dict | None = None) -> dict[str, dict]:
    """{subsidiary: {"parent", "pct"}} for each counted member whose parent is counted too; with `figs`, one business's accounts filed twice as well (_twins)."""
    out = {}
    for s, c in companies.items():
        p = c.parent
        if s in counted and p is not None and p.symbol in counted and p.symbol != s:
            out[s] = {"parent": p.symbol, "pct": p.pct}
    for s, l in _twins(companies, counted, figs or {}).items():
        if s not in out and out.get(l["parent"], {}).get("parent") != s:
            out[s] = l
    return out


def netted(values: dict[str, float], key: str, link: dict[str, dict], everyone: dict[str, float] | None = None) -> tuple[dict[str, float], list[dict]]:
    """The values of one sum's members, netted (`key` "revenue" or "cap"), and what was netted ([{symbol, parent, how}]). `values` is only the
    sum's members; `everyone` the same figure of every counted member (a subsidiary counted in another sum)."""
    out, notes = dict(values), []
    for sub, l in link.items():
        par = l["parent"]
        if key == "revenue":
            if sub in out and par in out:
                notes.append({"symbol": sub, "parent": par, "how": "the same business's revenue, counted once" if l.get("same") else "in its parent's consolidated revenue; left out"})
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
