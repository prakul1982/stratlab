"""fix155 (owner, 8 Dec: "you trigger the admin re-check"): escalated issues tried again from the start, from Admin."""
from datetime import datetime, timedelta, timezone

from app import autofix as A


def test_escalated_issues_are_tried_again_and_listed_again_if_still_failing(monkeypatch):
    kept = {}
    monkeypatch.setattr(A, "load", lambda: kept.get("st") or A._empty())
    monkeypatch.setattr(A, "save", lambda st: kept.__setitem__("st", st))
    runs = []
    check = A.Check(id="theme-gaps:US:x", name="Theme data gaps: x (US)", problem="2 members lack data", fix=lambda: runs.append(1),
                    fix_text="read again", action="Open the theme", to="/admin", mail=False)
    t0 = datetime(2026, 12, 5, tzinfo=timezone.utc)
    st = A._empty()
    for h in range(0, 200, 6):                 # every try spent, then escalated
        st = A.sweep([check], t0 + timedelta(hours=h), st, run=lambda c: (True, ""))
    kept["st"] = st
    assert st["open"][check.id].get("escalated")
    now = t0 + timedelta(days=3)
    assert A.retry(now=now) == 1
    issue = kept["st"]["open"][check.id]
    assert not issue.get("escalated") and issue["tried"] == [] and issue["next"] == A._at(now)
    assert A.retry(["other"], now=now) == 0
    done = []
    st = A.sweep([check], now, kept["st"], run=lambda c: (done.append(1) or True, ""))
    assert done == [1]                          # tried again at once
    gone = A.sweep([A.Check(id=check.id, name=check.name, problem="", fix=check.fix, fix_text="read again", to="/admin")], now, st)
    assert check.id not in gone["open"]          # cleared once its problem is gone


def test_a_mailed_issue_is_listed_again_without_a_second_mail(monkeypatch):
    st = A._empty()
    issue = {"id": "x", "mailed": "2026-12-05T00:00:00+00:00"}
    sent = []
    A.escalate(st, datetime(2026, 12, 8, tzinfo=timezone.utc), A.Check(id="x", name="X", problem="p", to="/admin"), issue,
               send=lambda s, t: sent.append(s) or True)
    assert issue.get("escalated") and sent == []
