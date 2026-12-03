"""Family portfolios: an account can keep a few family members' investments next to its own (Settings -> Family).

A member is a name, a relation, an optional PAN (kept sealed, shown masked) and the account owner's consent that they have the
person's permission to track their investments (DPDP: the checkbox and the date are stored). The limit is by plan: Free 0, Basic 1,
Pro 4 (plans.family_members).

Where a member's data lives. Every per-person store (holdings, mutual funds, net worth, money calendar, tax inputs, the statement
inbox) is keyed by one id string. The account owner's rows use the account id (member_id null, as before: existing data stays the
owner's). A member's rows use `<account id>~<member id>`: the same code reads and writes them, and no query can reach them without
the account id in front, so one account can never read another's members. A request names a member with the X-Member header;
`member_profile` checks that the member is in the signed-in account's own list before anything is read, else it is a 404.
"Whole family" (`X-Member: family`) is a read-only sum of the owner and the active members, for holdings, mutual funds and net
worth; tax is always one person's (PAN) and never added up."""
import json
import re
import secrets
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException

from . import db, plans
from .auth import current_profile

KEY = "family:"                       # family:<account id> = {"members": [{id, name, relation, pan_last4, pan (sealed), consent, created_at}]}
SEP = "~"
ALL = "all"                           # the read-only whole-family id: <account id>~all
MEMBER_RX = re.compile(r"^m[0-9a-f]{10}$")
PAN_RX = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
RELATIONS = ("Spouse", "Parent", "Child", "Sibling", "Other")
CONSENT_TEXT = "I have this person's permission to track their investments."
MEMBER_STEPS = ("connect", "holdings", "networth", "tax")      # the user_data steps that hold a person's own figures


def scoped(uid: str, member_id: str | None) -> str:
    """The id a person's rows are stored under: the account id for the owner, `<account id>~<member id>` for a member."""
    return f"{uid}{SEP}{member_id}" if member_id else uid


def split(sid: str) -> tuple[str, str | None]:
    uid, _, mid = (sid or "").partition(SEP)
    return uid, (mid or None)


def is_member(sid: str) -> bool:
    return SEP in (sid or "")


def is_all(sid: str) -> bool:
    return (sid or "").endswith(SEP + ALL)


def limit_for(plan: str) -> int:
    return plans.PLANS[plan]["family_members"]


def _clean_name(v) -> str:
    return " ".join(str(v or "").split())[:60]


def _rows(uid: str) -> list[dict]:
    got = db.json_value(db.get_setting(KEY + uid), {})
    rows = got.get("members") if isinstance(got, dict) else None
    return [m for m in rows or [] if isinstance(m, dict) and MEMBER_RX.match(str(m.get("id") or ""))]


def members(uid: str) -> list[dict]:
    """The account's members as stored (with the sealed PAN): for the server's own use, never sent out."""
    return _rows(uid)


def count(uid: str) -> int:
    return len(_rows(uid))


def counts() -> dict[str, int]:
    """{account id: number of members} for Admin's users list: only the number, parsed without keeping a name or a PAN."""
    out = {}
    for k, raw in db.all_settings_with_prefix(KEY):
        got = db.json_value(raw, {})
        n = len(got.get("members") or []) if isinstance(got, dict) and isinstance(got.get("members"), list) else 0
        if n:
            out[k[len(KEY):]] = n
    return out


def mask_pan(last4: str | None) -> str | None:
    return "XXXXXX" + last4 if last4 and len(last4) == 4 else None


def public(m: dict, locked: bool = False) -> dict:
    """A member as the UI and the data export see them: the PAN only masked, never the sealed copy."""
    return {"id": m["id"], "name": m.get("name") or "", "relation": m.get("relation") or "Other", "pan": mask_pan(m.get("pan_last4")),
            "consent": m.get("consent") or None, "created_at": m.get("created_at"), "locked": locked}


def active_ids(uid: str, plan: str) -> list[str]:
    """The members the plan covers: the oldest ones up to its limit. A member past the limit (the plan went down) keeps their data but
    is locked until the plan allows them again or they are deleted."""
    return [m["id"] for m in _rows(uid)][:limit_for(plan)]


def view(profile: dict) -> dict:
    uid, plan = profile["id"], profile["_plan"]
    ok = set(active_ids(uid, plan))
    return {"members": [public(m, m["id"] not in ok) for m in _rows(uid)], "limit": limit_for(plan), "consent_text": CONSENT_TEXT,
            "relations": list(RELATIONS)}


def _bad(status: int, code: str, message: str):
    raise HTTPException(status, {"code": code, "message": message})


def add(profile: dict, name: str, relation: str, pan: str | None, consent: bool) -> dict:
    uid, plan = profile["id"], profile["_plan"]
    name = _clean_name(name)
    if not name:
        _bad(400, "bad_name", "Enter the family member's name.")
    if relation not in RELATIONS:
        _bad(400, "bad_relation", "Pick a relation from the list.")
    pan = (pan or "").strip().upper() or None
    if pan and not PAN_RX.match(pan):
        _bad(400, "bad_pan", "A PAN is five letters, four digits and a letter, like ABCDE1234F. Leave it empty if you prefer.")
    if consent is not True:
        _bad(400, "consent_needed", CONSENT_TEXT + " Tick the box to add the member.")
    cap = limit_for(plan)
    if cap <= 0:
        _bad(402, "family_limit", "Family portfolios are on Basic (1 member) and Pro (4 members).")
    sealed = None
    if pan:
        from .connect import vault
        if vault.ready():
            sealed = vault.seal(pan)
    now = datetime.now(timezone.utc)
    rec = {"id": "m" + secrets.token_hex(5), "name": name, "relation": relation, "pan_last4": pan[-4:] if pan else None,
           "consent": {"given": True, "text": CONSENT_TEXT, "date": now.date().isoformat(), "at": now.isoformat(timespec="seconds")},
           "created_at": now.isoformat(timespec="seconds")}
    if sealed:
        rec["pan"] = sealed
    made: list[dict] = []

    def go(raw):
        got = db.json_value(raw, {})
        rows = [m for m in (got.get("members") if isinstance(got, dict) else None) or [] if isinstance(m, dict)]
        if len(rows) >= cap:
            made[:] = []
            return None
        made[:] = [rec]
        return json.dumps({"members": rows + [rec]})
    db.update_setting(KEY + uid, go)
    if not made:
        _bad(402, "family_limit", f"Your plan keeps up to {cap} family member{'s' if cap != 1 else ''}. Delete one to add another.")
    return public(rec)


def find(uid: str, mid: str) -> dict | None:
    return next((m for m in _rows(uid) if m["id"] == mid), None)


def erase_member_data(sid: str) -> None:
    """Every figure kept for one member, by the same steps that erase an account's own data (user_data); raises if one fails."""
    from . import user_data
    steps = {k: fn for k, _, fn in user_data.STEPS}
    failed = []
    for k in MEMBER_STEPS:
        try:
            steps[k](sid)
        except Exception as e:
            failed.append(f"{k}: {type(e).__name__}")
    if failed:
        raise RuntimeError("; ".join(failed))


def remove(profile: dict, mid: str, typed_name: str) -> None:
    """Delete a member and their data, once their name is typed exactly (case aside)."""
    uid = profile["id"]
    m = find(uid, mid) if MEMBER_RX.match(mid or "") else None
    if not m:
        _bad(404, "member_not_found", "That family member isn't on your account.")
    if _clean_name(typed_name).casefold() != _clean_name(m.get("name")).casefold():
        _bad(400, "confirm_mismatch", "Type the member's name exactly to confirm.")
    try:
        erase_member_data(scoped(uid, mid))
    except RuntimeError:
        _bad(500, "erase_failed", "Some of their data couldn't be deleted. Nothing was removed: try again.")

    def go(raw):
        got = db.json_value(raw, {})
        rows = [x for x in (got.get("members") if isinstance(got, dict) else None) or [] if isinstance(x, dict) and x.get("id") != mid]
        return json.dumps({"members": rows}) if rows else db.REMOVE
    db.update_setting(KEY + uid, go)


def erase_all(uid: str) -> int:
    """Every member of the account and their data (Delete my data, closing the account). The member list stays until every member's
    data is gone, so a failed step can be run again."""
    rows = _rows(uid)
    for m in rows:
        erase_member_data(scoped(uid, m["id"]))
    db.delete_setting(KEY + uid)
    return len(rows)


# ---------- the request's member ----------
def _resolve(profile: dict, x_member: str | None, allow_family: bool) -> dict:
    """The signed-in profile, or, with X-Member, the same profile standing for one of the account's own members (its id is the member's
    scoped id; `account_id` stays the account's). "family" is the read-only whole-family sum, where `allow_family`. A member that isn't
    on this account is a 404 and one past the plan's limit is locked (402): the account id comes from the sign-in, never from the request."""
    mid = (x_member or "").strip()
    if not mid or mid.lower() in ("me", "self", "owner"):
        return profile
    uid = profile["id"]
    if mid.lower() == "family":
        if not allow_family:
            _bad(400, "one_person", "Whole family is a read-only total, and tax is kept per person (by PAN), never added up. Pick one person.")
        if not active_ids(uid, profile["_plan"]):
            _bad(402, "family_limit", "Whole family needs at least one family member on your plan.")
        return {**profile, "id": scoped(uid, ALL), "account_id": uid, "member_id": ALL, "member_name": "Whole family"}
    m = find(uid, mid) if MEMBER_RX.match(mid) else None
    if not m:
        _bad(404, "member_not_found", "That family member isn't on your account.")
    if mid not in active_ids(uid, profile["_plan"]):
        _bad(402, "family_locked", "Your plan no longer covers this family member. Upgrade, or delete a member.")
    return {**profile, "id": scoped(uid, mid), "account_id": uid, "member_id": mid, "member_name": m.get("name")}


def family_profile(profile=Depends(current_profile), x_member: str | None = Header(None)) -> dict:
    """For reads that add up: me, one member, or the whole family."""
    return _resolve(profile, x_member, True)


def person_profile(profile=Depends(current_profile), x_member: str | None = Header(None)) -> dict:
    """For one person's figures (tax, the calendar, imports): me or one member, never the sum. Also what every change uses."""
    return _resolve(profile, x_member, False)


def deps_for(profile_dep):
    """(family_profile, person_profile) built on a given sign-in dependency, for routers that are handed theirs (make_router)."""
    def fam(profile=Depends(profile_dep), x_member: str | None = Header(None)) -> dict:
        return _resolve(profile, x_member, True)

    def person(profile=Depends(profile_dep), x_member: str | None = Header(None)) -> dict:
        return _resolve(profile, x_member, False)
    return fam, person


def owner_profile(profile=Depends(current_profile), x_member: str | None = Header(None)) -> dict:
    """For what stays the account owner's own (reminders and the calendar feed go to the owner): a member named is refused."""
    if (x_member or "").strip().lower() not in ("", "me", "self", "owner"):
        _bad(400, "owner_only", "This is set for your own account only.")
    return profile


def sum_ids(uid: str) -> list[str]:
    """The ids a whole-family read adds up: the owner's, then each member the account's plan covers."""
    try:
        plan = plans.access_plan(db.cached_profile(uid))
    except Exception:
        plan = "free"
    return [uid] + [scoped(uid, i) for i in active_ids(uid, plan)]


# ---------- Settings -> Family ----------
from fastapi import APIRouter  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

router = APIRouter(prefix="/family", tags=["family"])


class MemberReq(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    relation: str = Field("Other", max_length=20)
    pan: str | None = Field(None, max_length=12)
    consent: bool = False


class RemoveReq(BaseModel):
    name: str = Field("", max_length=80)


@router.get("")
def family_view(profile=Depends(current_profile)):
    return view(profile)


@router.post("/members")
def family_add(req: MemberReq, profile=Depends(current_profile)):
    """Add a member. The consent box must be ticked: its date is stored with the member."""
    m = add(profile, req.name, req.relation, req.pan, req.consent)
    return {"member": m, **view(profile)}


@router.post("/members/{mid}/delete")
def family_remove(mid: str, req: RemoveReq, profile=Depends(current_profile)):
    """Delete a member and every figure kept for them, once their name is typed."""
    remove(profile, mid, req.name)
    return {"deleted": True, **view(profile)}
