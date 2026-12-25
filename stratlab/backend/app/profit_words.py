"""Whose profit a net profit line is, in one place (invest236: HDFC Bank's ₹21,537 crore for a quarter stood beside no word that it is the group's,
before the subsidiaries' other owners' part, while the press leads with the standalone ₹19,510 crore). Every table of quarters says it with
quarter_note: the company page, its statements card, the public pages and the company deck."""
from __future__ import annotations


def quarter_note(region: str, basis: str | None) -> str:
    """The line under a table of quarters; "" when the accounts' basis isn't known, and for a US company (it files one set of accounts)."""
    if region != "IN":
        return ""
    if basis == "consolidated":
        return "Net profit is consolidated (the company with its subsidiaries), before the part that belongs to minority shareholders of the subsidiaries."
    if basis == "standalone":
        return "Net profit is standalone (the company alone, without its subsidiaries)."
    return ""
