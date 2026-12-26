"""feat207cal: the exit survey, one optional question, "What stopped you?", asked when a person
- cancels a paid plan (shown after the cancel has gone through, in Account),
- deletes their account (shown after it is deleted, on the page that says so), or
- leaves the Plans page after looking at it for a while without buying (a signed-in Free account, at most once in 30 days per
  device, never one of StratLab's own accounts: the browser decides when to show it, the server takes the answer).

It never blocks or delays the cancel or the delete: the question comes after them, and can be skipped.

What is kept, in the `exit_survey` table (app/pgdb.py's schema): when, where it was asked (cancel, delete, plans), the reason
(one of REASONS), a few words for "Missing a feature" or "Other" (cleaned: no control characters, no email addresses or long
numbers, at most TEXT_MAX characters), the plan the person was on, whether the account is one of StratLab's own (left out of
Admin's counts) and the account id, nothing else: no email, no name, no address. An answer given after the account was deleted
has no account id (the account is gone), and deleting an account or its data removes the id from its earlier answers.

Bounded: MAX_PER_DAY answers a day for the whole site, a few an hour and a day per account, one per delete ticket, and answers
older than KEEP_DAYS are pruned as new ones come. Admin → People → Feedback shows the counts by reason by week and the recent words."""
import re
import threading
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from . import admin, db, guard, mail_tokens
from .auth import current_profile
from .responses import err

TABLE = "exit_survey"
REASONS = {"price": "Too expensive", "feature": "Missing a feature", "trust": "Didn't trust the data", "exploring": "Just exploring",
           "other": "Other"}
WITH_TEXT = ("feature", "other")
WHERE = {"cancel": "Cancelled a plan", "delete": "Deleted the account", "plans": "Left the Plans page"}
TEXT_MAX = 200
MAX_PER_DAY = 300                 # answers a day, the whole site: a flood can't fill the table
ACCOUNT_HOUR, ACCOUNT_DAY = 3, 6
ADDRESS_HOUR = 10                 # answers after a delete, from one address an hour (each also needs its ticket)
KEEP_DAYS = 730
WEEKS = 12
RECENT = 50
TICKET = "exit_delete"            # mail_tokens purpose of the ticket the delete hands back (one hour)
PLANS_SHOW_SECS = 12              # the browser's wait on Plans before the question may be asked (frontend/src/lib/exitSurvey.ts)
PLANS_EVERY_DAYS = 30

router = APIRouter()
_lock = threading.Lock()
_day = {"day": "", "n": 0}
_used: "OrderedDict[str, float]" = OrderedDict()     # delete tickets already answered, newest last (bounded)
_USED_MAX = 5000


class Answer(BaseModel):
    reason: Literal["price", "feature", "trust", "exploring", "other"]
    text: str = Field("", max_length=1000)
    where: Literal["cancel", "plans"]


class DeletedAnswer(BaseModel):
    reason: Literal["price", "feature", "trust", "exploring", "other"]
    text: str = Field("", max_length=1000)
    ticket: str = Field(..., min_length=10, max_length=400)


EMAIL = re.compile(r"[^\s@]{1,64}@[^\s@]{1,190}\.[A-Za-z]{2,}")
NUMBER = re.compile(r"\+?\d[\d\s-]{7,}\d")
LINK = re.compile(r"\bhttps?://\S+", re.I)


def clean_text(s: str, reason: str) -> str:
    """The few words kept with "Missing a feature" or "Other": one line, no control characters, no email address, phone
    number or link (the account id is all that names the person), at most TEXT_MAX characters. Any other reason keeps none."""
    if reason not in WITH_TEXT:
        return ""
    t = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]", " ", s or "")
    t = EMAIL.sub("[email]", t)
    t = LINK.sub("[link]", t)
    t = NUMBER.sub("[number]", t)
    t = " ".join(t.split())
    return t[:TEXT_MAX].strip()


def _today() -> str:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()


def _room() -> None:
    """The site-wide cap for the day (India time)."""
    with _lock:
        day = _today()
        if _day["day"] != day:
            _day.update(day=day, n=0)
        if _day["n"] >= MAX_PER_DAY:
            err(429, "slow_down", "Thanks: answers are paused for today. Nothing else is affected.")
        _day["n"] += 1


def _prune() -> None:
    try:
        cut = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat()
        db.sb().table(TABLE).delete(returning="minimal").lt("created_at", cut).execute()
    except Exception as e:
        print("exit survey prune failed:", type(e).__name__)


def store(*, reason: str, text: str, where: str, plan: str, user_id: str | None, internal: bool) -> dict:
    row = {"user_id": user_id, "where_asked": where, "reason": reason, "detail": clean_text(text, reason) or None,
           "plan": plan if plan in ("free", "basic", "pro") else "free", "internal": bool(internal)}
    db.sb().table(TABLE).insert(row).execute()
    if _day["n"] % 50 == 1:                 # now and then, not on every answer
        _prune()
    return {"ok": True}


def ticket_for(uid: str) -> str:
    """Handed back by the account delete, for the one answer the page may send once the account is gone."""
    return mail_tokens.make(uid, TICKET)


@router.post("/me/exit-survey")
def answer(req: Answer, profile=Depends(current_profile)):
    """One answer from a signed-in person, after a cancel or on leaving Plans. Optional; nothing else depends on it."""
    from . import main, product_analytics
    if profile.get("_view_as"):                 # the owner viewing the app as a plan: not a real answer
        return {"ok": True, "kept": False}
    main.throttle(profile, "exit_survey", ACCOUNT_HOUR, 3600, "That's a few answers already. Thanks.")
    main.throttle(profile, "exit_survey_day", ACCOUNT_DAY, 86400, "That's a few answers already today. Thanks.")
    _room()
    store(reason=req.reason, text=req.text, where=req.where, plan=str(profile.get("_paid_plan") or profile.get("plan") or "free"), user_id=str(profile["id"]),
          internal=product_analytics.internal(profile))
    return {"ok": True, "kept": True}


@router.post("/public/exit-survey")
def answer_deleted(req: DeletedAnswer, request: Request):
    """The answer after an account was deleted: the account is gone, so the delete's one-hour ticket stands in for the sign-in,
    once. Nothing about the account is kept with it."""
    from . import main
    main.throttle({"id": "ip:" + guard.address(request.scope)}, "exit_survey", ADDRESS_HOUR, 3600, "That's a few answers already. Thanks.")
    got = mail_tokens.read(req.ticket, TICKET)
    if not got:
        err(400, "bad_ticket", "This question has closed. Thanks all the same.")
    sig = req.ticket.rsplit(".", 1)[-1]
    with _lock:
        if sig in _used:
            err(409, "answered", "Thanks: your answer is already in.")
        _used[sig] = datetime.now().timestamp()
        while len(_used) > _USED_MAX:
            _used.popitem(last=False)
    _room()
    store(reason=req.reason, text=req.text, where="delete", plan="free", user_id=None, internal=False)
    return {"ok": True, "kept": True}


def forget(uid: str) -> int:
    """An account's data deleted, or the account closed: its answers stay in the counts, without the account id."""
    rows = db.sb().table(TABLE).update({"user_id": None}, count="exact", returning="minimal").eq("user_id", str(uid)).execute()
    return rows.count or 0


def mine(uid: str) -> list[dict]:
    """The person's own answers, for "Download all my data"."""
    rows = db.sb().table(TABLE).select("created_at,where_asked,reason,detail,plan").eq("user_id", str(uid)).order("created_at").execute().data or []
    return [{"at": r.get("created_at"), "where": r.get("where_asked"), "reason": REASONS.get(r.get("reason"), r.get("reason")),
             "words": r.get("detail")} for r in rows]


def week_of(iso: str) -> str:
    """The Monday (India time) of the week an answer came in."""
    t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    d = t.astimezone(timezone(timedelta(hours=5, minutes=30))).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def report(today: date | None = None) -> dict:
    """Admin: the answers of the last WEEKS weeks by reason and week (StratLab's own accounts left out and counted apart),
    by where they were asked, and the most recent words."""
    today = today or date.fromisoformat(_today())
    monday = today - timedelta(days=today.weekday())
    weeks = [(monday - timedelta(weeks=i)).isoformat() for i in range(WEEKS)]
    since = datetime.combine(date.fromisoformat(weeks[-1]), datetime.min.time(), timezone(timedelta(hours=5, minutes=30)))
    rows = db.paged(lambda: db.sb().table(TABLE).select("id,created_at,where_asked,reason,detail,plan,internal").gte("created_at", since.isoformat()))
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    own = sum(1 for r in rows if r.get("internal"))
    rows = [r for r in rows if not r.get("internal")]
    by_week = {w: {k: 0 for k in REASONS} for w in weeks}
    where = {k: {r: 0 for r in REASONS} for k in WHERE}
    for r in rows:
        w = week_of(r["created_at"])
        if w in by_week and r.get("reason") in REASONS:
            by_week[w][r["reason"]] += 1
        if r.get("where_asked") in where and r.get("reason") in REASONS:
            where[r["where_asked"]][r["reason"]] += 1
    recent = [{"at": r["created_at"], "where": r.get("where_asked"), "reason": r.get("reason"), "plan": r.get("plan"), "text": r["detail"]}
              for r in rows if r.get("detail")][:RECENT]
    totals = {k: sum(by_week[w][k] for w in weeks) for k in REASONS}
    return {"reasons": REASONS, "where": WHERE, "weeks": [{"week": w, "counts": by_week[w], "total": sum(by_week[w].values())} for w in weeks],
            "totals": totals, "total": sum(totals.values()), "by_where": where, "recent": recent, "own_left_out": own,
            "rules": {"plans_secs": PLANS_SHOW_SECS, "plans_every_days": PLANS_EVERY_DAYS, "per_day": MAX_PER_DAY, "keep_days": KEEP_DAYS}}


@router.get("/admin/exit-survey")
def admin_report(profile=Depends(admin.admin_profile)):
    return report()
