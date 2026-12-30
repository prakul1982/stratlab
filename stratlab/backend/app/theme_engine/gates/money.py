"""rel225 (the analyst's review, F2: every US full analysis and both US themes were labelled "₹ crore" and "₹ a share" over dollar figures): N10, a
document of the US market carries no rupee sign and no crore, lakh or rupee in its own words or figures (P0: such a document is not served), the
theme's and the company's alike. Another's words printed as they are (a filing's title, an "outlet") are left alone; AI text that says one is a P1.
A US-listed company that reports in rupees (an Indian company's depositary shares) is not read: its figures are in them."""
from __future__ import annotations

import re

from ..contracts import Finding
from ..docs.fmt import other_money

RUPEES = re.compile(r"₹|\bcrores?\b|\blakhs?\b|\brupees?\b|\bRs\.?\s?\d", re.I)
# a document's own names and plumbing, never printed as a sentence of ours: a company's name can hold any word
SKIP = ("ref", "url", "name", "symbol", "key", "id", "kind", "outlet")


def _walk(x, where: str, ai: bool, out: list) -> None:
    if isinstance(x, dict):
        if x.get("outlet"):
            return
        ai = ai or bool(x.get("ai"))
        for k, v in x.items():
            if isinstance(v, str) and k in SKIP:
                continue
            _walk(v, where, ai, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _walk(v, where, ai, out)
    elif isinstance(x, str) and (m := RUPEES.search(x)):
        out.append((where, ai, x[max(0, m.start() - 30):m.end() + 30]))


ACCOUNTS = ("st:", "sa:", "pl:", "fund:", "uses:", "q:", "per100:")       # the refs of an amount in the money the accounts are filed in


def _foreign(x, where: str, cur: str, out: list) -> None:
    """ov252 (NetEase's "$112.6 bn" of yuan): a filed amount of a company whose accounts are in another currency, printed with a dollar or a rupee sign."""
    if isinstance(x, dict):
        t = x.get("text")
        if isinstance(t, str) and ("$" in t or "₹" in t) and str(x.get("ref") or "").startswith(ACCOUNTS):
            out.append((where, cur, t))
        for v in x.values():
            _foreign(v, where, cur, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _foreign(v, where, cur, out)


def check(spec: dict, region: str, kind: str = "", unit: str = "") -> list[Finding]:
    """The findings of one DocSpec (as plain data). `unit`: the unit the company's or theme's figures are in."""
    if cur := other_money(unit):
        bad: list = []
        for s in spec.get("sections") or []:
            _foreign({k: v for k, v in s.items() if k != "blocks"}, f"{kind}:{s.get('id') or ''}", cur, bad)
            for b in s.get("blocks") or []:
                _foreign(b, f"{kind}:{s.get('id') or ''}.{b.get('id') or b.get('kind') or ''}", cur, bad)
        if bad:
            return [Finding(code="N10", severity="P0", subject=w, message=f"'{t}' for an amount filed in {c}") for w, c, t in dict.fromkeys(bad)][:20]
    if region != "US" or "INR" in str(unit) or "₹" in str(unit):
        return []
    out = []
    for s in spec.get("sections") or []:
        got: list = []
        _walk({k: v for k, v in s.items() if k != "blocks"}, f"{kind}:{s.get('id') or ''}", False, got)
        for b in s.get("blocks") or []:
            _walk(b, f"{kind}:{s.get('id') or ''}.{b.get('id') or b.get('kind') or ''}", False, got)
        seen = set()
        for where, ai, said in got:
            if (where, ai) in seen:
                continue
            seen.add((where, ai))
            out.append(Finding(code="N10", severity="P1" if ai else "P0", subject=where, message=f"rupee words in a US document: '{said}'"[:300]))
    return out
