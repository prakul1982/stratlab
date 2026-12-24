"""Whether a return has to be filed for a year, from the figures in this account: never a flat "No" (Release 225, the taxpayer review's
P0-1: "Return needed: No" for a person with US shares and a loss to carry forward).

Income within the basic exemption limit is only one of the law's tests. A resident has to file all the same when, in the year:
- total income before Chapter VI-A's deductions is over the limit (sixth proviso to section 139(1): the old regime's 80C and the like do
  not count for this test),
- they held any asset outside India, US shares included (fourth proviso to section 139(1): a resident other than not ordinarily resident;
  https://www.incometaxindia.gov.in/w/section-139-65),
- TDS and TCS came to ₹25,000 or more (₹50,000 for a resident aged 60 or more), or business turnover was over ₹60 lakh (seventh proviso and
  rule 12AB, from FY 2021-22: CBDT Notification 37/2022, https://www.incometaxindia.gov.in/w/rule-12ab and
  https://taxguru.in/income-tax/situations-itr-filing-mandatory.html),
and a loss is carried forward only when the return is filed by its due date (sections 80 and 139(3)): not a duty, so it carries no late fee,
but the loss is lost without it. The seventh proviso has more tests these files can't see (₹1 crore in current accounts, ₹50 lakh in savings
accounts, ₹2 lakh of foreign travel, ₹1 lakh of electricity), so the page says they exist. The Income-tax Act, 2025 keeps the same categories
from tax year 2026-27 in section 263(1) (the department's own FAQ:
https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/%20income%20tax%20returns-faq), and rule 163 of the Income-tax
Rules, 2026 the same ₹60 lakh limit (https://www.incometaxindia.gov.in/w/rule-163-1). Facts from the user's own figures, never advice."""
from .tax_lots import money

RULE_12AB_FY = 2021               # Notification 37/2022 (21 April 2022): returns for AY 2022-23 on
TDS_LIMIT, TDS_LIMIT_60 = 25000.0, 50000.0
TURNOVER_LIMIT = 6000000.0
OTHER_TESTS = ("Other tests can still need one, such as an asset outside India, ₹1 crore put in current accounts or ₹50 lakh in savings accounts, "
               "over ₹2 lakh of foreign travel or over ₹1 lakh of electricity (section 139(1))")
KIND = {"st": "short-term capital", "lt": "long-term capital", "speculative": "intraday", "business": "F&O"}


def losses(y: dict) -> dict[str, float]:
    """The year's own losses left to carry forward, by kind, from a with_total() year."""
    t = y.get("total") or {}
    cf = y.get("carry_forward") or {}
    own = (t.get("carry_forward") or {}) if t.get("available") else {
        "speculative": max(0.0, -((y.get("intraday") or {}).get("pnl") or 0.0)), "business": max(0.0, -((y.get("business") or {}).get("net") or 0.0))}
    out = {**{k: cf.get(k) or 0.0 for k in ("st", "lt")}, **{k: own.get(k) or 0.0 for k in ("speculative", "business")}}
    return {k: round(v, 2) for k, v in out.items() if v > 0.5}


def duty(fy: int, income: float, exempt: float | None, *, deductions: float = 0.0, resident: bool = True, age: str = "below60",
         foreign: bool = False, credits: float = 0.0, turnover: float = 0.0, loss: dict[str, float] | None = None) -> dict:
    """{"answer": "yes" (the law needs one), "loss" (only to carry a loss forward), "income_only" (nothing here needs one, by income alone) or
    None (no income and nothing else: nothing to say), "why": [plain reasons], "text": one line or None}."""
    why = []
    gross = income + deductions
    if exempt is not None and gross > exempt:
        why.append(f"total income {money(gross)}{' before deductions' if deductions else ''} is over the {money(exempt)} basic exemption limit (section 139(1))")
    if foreign and resident:
        why.append("you held shares outside India in the year, and a resident who does has to file whatever the income (section 139(1), fourth proviso)")
    if fy >= RULE_12AB_FY:
        limit = TDS_LIMIT_60 if resident and age != "below60" else TDS_LIMIT
        if credits >= limit:
            why.append(f"TDS and TCS of {money(credits)} are {money(limit)} or more (rule 12AB)")
        if turnover > TURNOVER_LIMIT:
            why.append(f"business turnover of {money(turnover)} is over {money(TURNOVER_LIMIT)} (rule 12AB)")
    lost = [(k, v) for k, v in (loss or {}).items() if v > 0.5]
    carry = ("the " + " and ".join(f"{KIND[k]} loss of {money(v)}" for k, v in lost)
             + " carries forward only when the return is filed by its due date (sections 80 and 139(3))") if lost else None
    within = (f"total income {money(gross)} is within the {money(exempt)} basic exemption limit (section 139(1))" if exempt is not None else None)
    if why:
        return _said("yes", why + ([carry] if carry else []), None)
    if carry:
        return _said("loss", [carry], within)
    if gross > 0.5 and within:
        return _said("income_only", [], within)
    return _said(None, [], None)


def _said(answer: str | None, why: list[str], within: str | None) -> dict:
    d = {"answer": answer, "why": why, "within": within}
    return {**d, "text": text(d)}


def text(d: dict, left_out: str = "") -> str | None:
    """A duty() in one line; `left_out`: what the income doesn't count, said right after it ("; dividends of ₹1,800 are not counted in it")."""
    alone = f"Income alone doesn't need one: {d['within']}{left_out}" if d.get("within") else ""
    if d.get("answer") == "yes":
        return "Yes: " + "; ".join(d["why"])
    if d.get("answer") == "loss":
        return f"Yes, to carry the loss forward: {d['why'][0]}" + (f". {alone}" if alone else "")
    return f"{alone}. {OTHER_TESTS}" if d.get("answer") == "income_only" else None
