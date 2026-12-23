"""H: gate X, the checks of "What most investors miss" (company plan section 7 "X"). Run per flag by flags/rules.apply (a flag failing a
P0 check is held with why and never printed) and again on the DocSpec (`check_doc`: any printed flag failing is a P0 of the deck).

- X1 (P0) sourced: every fact has its document kind, title, filing date and URL, or the stored statement or table and its period (a
  "statement", "shareholding", "quarters", "lens" or "filings" source); a v2 fact (an annual report's) also needs its page.
- X2 (P0) reproduces: the check worked out again on the model under the rule's version gives the same measure and the same facts.
- X3 (P0) worded by template: every fact names a template of its own check, fills every slot with a value of the slot's kind (a label
  slot holds a period label or one of wording.LABELS' words, never free text), and the readings are the check's own two; the filled
  words carry no banned word (wording.banned: the advice line's words, no intent, no story, no verdict).
- X4 (P0) fair comparison: an industry figure only from rules.json's baseline_min_n companies or more of the same family on the same
  period basis (the baseline's period end within 15 months of the company's); without one the standing is "no_comparison".
- X5 (P0) dated: the flag names its period and every fact its date; a flag whose latest fact is older than history_years is "history",
  never "shown".
- X6 (P1) the company's side: where a filing the flag rests on carries an explanation (a resignation's reason, a rating's rationale), it is
  quoted.
- X7 (P1) balance: every positive that stands out is in the deck; the flags page's headline says "N checks run; M stand out".
- X8 (P0) no verdict: no composite score, rank, letter or "red flag" label on the flags or positives pages.
- X9 (P0) holds respected: a held flag (gate or owner) never prints."""
from __future__ import annotations

import re
from typing import Any

from ...theme_engine.contracts import Contract, Finding, to_json
from ..contracts import CompanyModel, Flag

STORED_KINDS = frozenset({"statement", "shareholding", "quarters", "lens", "filings", "ratings"})
PERIOD_LABEL = re.compile(r"^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (?:19|20)\d{2}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FLAG_SECTIONS = ("flags", "positives")
VERDICT = ("score", "scored", "rank", "ranked", "ranking", "grade", "graded", "red flag", "red flags", "verdict", "rating of the company is",
           "risk level", "risk score", "warning sign")


def _f(code: str, sev: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity=sev, subject=subject, message=message[:300])


def _x1(flag: Flag) -> list[Finding]:
    out = []
    subj = f"flag:{flag.id}"
    if not flag.facts:
        return [_f("X1", "P0", subj, "a flag with no fact")]
    for i, fa in enumerate(flag.facts):
        s = fa.source
        why = []
        if not s.kind:
            why.append("no document kind")
        if not s.title:
            why.append("no title")
        if not s.filed_at or not DATE.match(str(s.filed_at)[:10]):
            why.append("no filing date")
        if not (str(s.ref).startswith("http") or (s.kind in STORED_KINDS and s.ref)):
            why.append("no URL (or stored statement and period)")
        if s.kind == "annual_report" and s.page is None:
            why.append("an annual report's fact with no page")
        if why:
            out.append(_f("X1", "P0", subj, f"fact {i} ({fa.text_template_id}) not sourced: " + ", ".join(why)))
    return out


def _jsonable(x) -> Any:
    return to_json(x) if isinstance(x, Contract) else x


def _x2(flag: Flag, model: CompanyModel, extra: dict | None, today: str | None) -> list[Finding]:
    from ..flags import rules as R
    rule = R.by_id().get(flag.id)
    subj = f"flag:{flag.id}"
    if rule is None:
        return [_f("X2", "P0", subj, "no such check in rules.json")]
    if flag.rule.version != int(rule.get("version") or 1):
        return [_f("X2", "P0", subj, f"made under version {flag.rule.version} of the check, which is now {rule.get('version')}")]
    try:
        res = R.check(rule, model, extra, today)
    except Exception as e:
        return [_f("X2", "P0", subj, f"does not work out again: {type(e).__name__}")]
    if res is None:
        return [_f("X2", "P0", subj, "the model no longer gives this check")]
    a = _jsonable(flag.measure)
    b = _jsonable(res.measure)
    if (a or {}).get("value") != (b or {}).get("value"):
        return [_f("X2", "P0", subj, f"measure {(a or {}).get('value')} does not reproduce ({(b or {}).get('value')})")]
    if [_jsonable(x) for x in flag.facts] != [_jsonable(x) for x in res.facts]:
        return [_f("X2", "P0", subj, "its facts do not reproduce from the model")]
    return []


def _x3(flag: Flag) -> list[Finding]:
    from ..flags import wording as W
    subj = f"flag:{flag.id}"
    out = []
    prefix = ("kpi." if flag.id in W.KPI_RULES else f"{flag.id}.")
    for i, fa in enumerate(flag.facts):
        tid = fa.text_template_id
        if tid not in W.TEMPLATES or not tid.startswith(prefix):
            out.append(_f("X3", "P0", subj, f"fact {i}: '{tid}' is not a template of this check"))
            continue
        miss = W.missing_slots(tid, fa.slots)
        if miss:
            out.append(_f("X3", "P0", subj, f"fact {i}: slots not filled: {', '.join(miss)}"))
        for k, x in W.parts(tid):
            if k != "slot" or fa.slots.get(x) is None:
                continue
            kind, v = W.kind_of(tid, x, fa.slots), fa.slots[x]
            if kind in W.FIGURE_KINDS and (isinstance(v, bool) or not isinstance(v, (int, float))):
                out.append(_f("X3", "P0", subj, f"fact {i}: slot {x} is not a figure"))
            elif kind == "date" and not (isinstance(v, str) and DATE.match(v)):
                out.append(_f("X3", "P0", subj, f"fact {i}: slot {x} is not a date"))
            elif kind == "label" and not (isinstance(v, str) and (PERIOD_LABEL.match(v) or _kpi_name(flag, v))):
                out.append(_f("X3", "P0", subj, f"fact {i}: slot {x} is free text, not a period label"))
            elif kind == "labels" and not (isinstance(v, list) and all(isinstance(s, str) and PERIOD_LABEL.match(s) for s in v)):
                out.append(_f("X3", "P0", subj, f"fact {i}: slot {x} is not a list of period labels"))
            elif kind in ("role", "move", "opinion") and v not in W.LABELS[kind]:
                out.append(_f("X3", "P0", subj, f"fact {i}: slot {x} is not one of the {kind} words"))
        words = W.text(tid, {k: (v if W.kind_of(tid, k, fa.slots) != "quoted" else "") for k, v in fa.slots.items()})
        if W.banned(words):
            out.append(_f("X3", "P0", subj, f"fact {i}: banned words {W.banned(words)}"))
    one, other = W.READINGS.get(flag.id, ("", ""))
    if (flag.readings.one, flag.readings.other) != (one, other):
        out.append(_f("X3", "P0", subj, "its readings are not the check's own two"))
    return out


def _kpi_name(flag: Flag, v: str) -> bool:
    """A kpi check's name slot: the check's own name in rules.json (ours, no digit)."""
    from ..flags import rules as R
    from ..flags import wording as W
    return flag.id in W.KPI_RULES and v == (R.by_id().get(flag.id) or {}).get("name")


def _x4(flag: Flag) -> list[Finding]:
    from ..flags import rules as R
    subj = f"flag:{flag.id}"
    ind = flag.industry
    if ind is None:
        return [] if flag.standing == "no_comparison" else [_f("X4", "P0", subj, f"standing '{flag.standing}' with no industry figure")]
    need = int(R.load().get("baseline_min_n") or 8)
    out = []
    if ind.n < need:
        out.append(_f("X4", "P0", subj, f"an industry figure of {ind.n} companies ({need} needed)"))
    if flag.standing == "no_comparison":
        out.append(_f("X4", "P0", subj, "an industry figure with no standing"))
    m = re.search(r"/(\d{4}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4})/", ind.scope or "")
    if not m:
        out.append(_f("X4", "P0", subj, "the industry figure names no period"))
    return out


def _x5(flag: Flag, today: str | None) -> list[Finding]:
    from ..flags import rules as R
    subj = f"flag:{flag.id}"
    out = []
    if not (flag.period.label or flag.period.end):
        out.append(_f("X5", "P0", subj, "the flag names no period"))
    if any(not fa.source.filed_at for fa in flag.facts):
        out.append(_f("X5", "P0", subj, "a fact with no date"))
    latest = R.latest_fact(flag)
    if today and latest and flag.state == "shown":
        cut = R._years_back(today, int(R.load().get("history_years") or 3))
        if latest < cut:
            out.append(_f("X5", "P0", subj, f"its latest fact ({latest}) is over three years old: history, not shown"))
    return out


def _x6(flag: Flag, model: CompanyModel) -> list[Finding]:
    if flag.company_said is not None:
        return []
    refs = {fa.source.ref for fa in flag.facts if fa.source.ref}
    dates = {fa.source.filed_at for fa in flag.facts if fa.source.filed_at}
    if flag.id in ("management_exits", "auditor_change"):
        if any(c.reason_quote and ((c.url and c.url in refs) or c.date in dates) for c in model.management.changes):
            return [_f("X6", "P1", f"flag:{flag.id}", "a reason was filed and is not quoted")]
    if flag.id in ("rating_action", "rating_upgrade"):
        if any(r.rationale_quote and r.date in dates for r in model.ratings):
            return [_f("X6", "P1", f"flag:{flag.id}", "the agency's rationale was filed and is not quoted")]
    return []


def check_flag(flag: Flag, model: CompanyModel, extra: dict | None = None, today: str | None = None, baselines: dict | None = None) -> list[Finding]:
    """X1-X6 on one flag (X7-X9 are the document's)."""
    from ..flags import rules as R
    today = today or R.today_of(model)
    return _x1(flag) + _x2(flag, model, extra, today) + _x3(flag) + _x4(flag) + _x5(flag, today) + _x6(flag, model)


# ---------- the document ----------
def _doc(spec: Any) -> dict:
    return to_json(spec) if isinstance(spec, Contract) else dict(spec or {})


def _refs(x: Any, out: list) -> None:
    if isinstance(x, dict):
        r = x.get("ref")
        if isinstance(r, str):
            out.append(r)
        k = x.get("key")
        if isinstance(k, str) and k.startswith("flag:"):
            out.append(k)
        for v in x.values():
            _refs(v, out)
    elif isinstance(x, list):
        for v in x:
            _refs(v, out)


def printed_ids(spec: Any) -> set[str]:
    """The flag ids a document prints (its "fl:*@<id>" and "flf:*@<id>.<i>" figures and its "flag:<id>" rows)."""
    got: list[str] = []
    for s in _doc(spec).get("sections") or []:
        _refs(s, got)
    out = set()
    for r in got:
        if r.startswith(("fl:", "flf:")) and "@" in r:
            out.add(r.split("@", 1)[1].split(".")[0])
        elif r.startswith("flag:"):
            out.add(r.split(":", 1)[1].split(":")[0])
    return out


def check_doc(model: CompanyModel, spec: Any, held: list | None = None, extra: dict | None = None, today: str | None = None) -> list[Finding]:
    """X1-X6 on every printed flag (a failure is a P0 of the deck), X7, X8 and X9 on the document."""
    from ..flags import rules as R
    from ..flags import wording as W
    from . import advice
    js = _doc(spec)
    secs = {s.get("kind") or s.get("id"): s for s in js.get("sections") or []}
    ids = printed_ids(js)
    out: list[Finding] = []
    by = {f.id: f for f in list(model.flags) + list(model.positives)}
    for fid in sorted(ids):
        f = by.get(fid)
        if f is None:
            out.append(_f("X9", "P0", f"flag:{fid}", "printed, and not a flag of the model (held or unknown)"))
            continue
        for x in check_flag(f, model, extra, today):
            out.append(x if x.severity != "P0" else _f(x.code, "P0", x.subject, "printed: " + x.message))
    held_ids = {(h.id if hasattr(h, "id") else str(h)) for h in held or []}
    for fid in sorted(ids & held_ids):
        out.append(_f("X9", "P0", f"flag:{fid}", "a held flag is printed"))
    if "flags" in secs:
        heads = " ".join(str(sp.get("text") or "") for sp in secs["flags"].get("headline_spans") or [])
        if "checks run" not in heads or not re.search(r"\bstands? out\b", heads):
            out.append(_f("X7", "P1", "company:flags", "the headline does not say how many checks ran and how many stand out"))
        for p in model.positives:              # R210: on its own page or, with one or two, beside the checks; each one is printed
            if R.stands_out(p) and p.id not in ids:
                out.append(_f("X7", "P1", f"flag:{p.id}", "a positive stands out and is not in the deck"))
    for kind in FLAG_SECTIONS:
        s = secs.get(kind)
        if s is None:
            continue
        for where, t in advice.ours(s):
            got = advice.banned_in(t, VERDICT) + [w for w in W.banned(t) if w in VERDICT]
            if got:
                out.append(_f("X8", "P0", f"company:{where}", f"a verdict word on a company: {', '.join(sorted(set(got)))}"))
    return out
