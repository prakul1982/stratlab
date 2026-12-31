"""What waits for a person in Admin, as three counts for Home (30 Dec 2026, the overhaul): the invites held for a look, the students who asked for
their price, and the customer and supplier names not settled yet. Counts only, never a name. One that can't be read is None and Home says nothing of it."""
from __future__ import annotations


def _invites() -> int:
    from . import invite_rewards
    return sum(1 for r in invite_rewards.all_rows().values() if r.get("status") == "review")


def _students() -> int:
    from . import offers
    return sum(1 for r in offers.requests() if r.get("status") == "pending")


def _names() -> int:
    from . import supply_links
    return supply_links.unsettled()


def counts() -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    for key, read in (("invites", _invites), ("students", _students), ("names", _names)):
        try:
            out[key] = read()
        except Exception as e:          # Home shows the rest without it
            print(f"admin waiting {key}:", str(e)[:120])
            out[key] = None
    return out
