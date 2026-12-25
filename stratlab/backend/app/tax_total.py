"""The total tax estimate for one financial year: slab tax on the user's other income, intraday (speculative) income
and F&O, commodity and currency (non-speculative business) income, the special rates on listed share gains (sections
111A and 112A), the section 87A rebate, surcharge and 4% cess, with the loss set-off rules between them.

The user gives these per year: the regime (new by default, or old), their other income (salary, interest and the
like, as one number, with how much of it is salary), under the old regime their deductions, their age band (below 60,
60 to 79, 80 and over) and whether they are resident in India. Everything else comes from the uploaded files.

Age only changes the old regime's basic exemption (₹2.5 lakh, ₹3 lakh for a resident aged 60 to 79, ₹5 lakh for a
resident aged 80 or more); the new regime's slabs are the same at every age. A non-resident gets ₹2.5 lakh at any age
under the old regime, no section 87A rebate (it is for residents only), and can't set the unused basic exemption
against gains taxed under sections 111A and 112A (the provisos there are for residents only); surcharge and cess are
as usual. Facts and arithmetic only; an estimate, never a view on which regime to pick or what to do.

Sources, checked year by year (YEAR_SOURCES names each year's own):
- Slabs, rebate and surcharge for AY 2026-27 (FY 2025-26), both regimes, by age and residency:
  https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1 (salaried),
  https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-2 (senior and super senior citizens),
  https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-0 (non-residents: no 87A, ₹2.5 lakh
  at any age).
- Sections 111A and 112A (rates, the 23 July 2024 switch, the ₹1.25 lakh exemption, the residents-only proviso on the
  basic exemption): https://www.pib.gov.in/PressReleasePage.aspx?PRID=2036604 (CBDT FAQs on the Budget 2024-25
  capital gains changes) and https://www.incometaxindia.gov.in/w/tax-on-long-term-capital-gains%E2%80%8B."""
import json
import math

from . import db, tax_due

KEY = "taxinputs:"                # taxinputs:<uid> = {"2025": {"regime", "other", "salary", "deductions", "age", "resident"}}
CESS = 0.04
SPECIAL_SC_CAP = 0.15             # surcharge on the tax on 111A and 112A gains, and on dividends (Finance Act 2020), is capped at 15%
# the 15% cap reaches gains under section 112 (debt fund units with indexation, foreign and unlisted shares, gold bonds) only
# from FY 2022-23 (Finance Act 2022, "long-term capital gains" in the proviso to the surcharge schedule): before that they
# carry the surcharge of their income level like slab income (RC3M-008)
SEC112_CAP_FY = 2022
SEC112 = frozenset({"lt_112", "lt_112i", "lt_us", "lt_usi", "lt_unit", "lt_uniti", "lt_unit10"})
MAX_AMOUNT = 1e11                 # ₹10,000 crore: anything typed above this is a mistake
FIRST_FY, LAST_FY = 2020, 2026

AGES = ("below60", "60to79", "80plus")
AGE_NAMES = {"below60": "below 60", "60to79": "60 to 79", "80plus": "80 or more"}
OLD_SLABS = [(250000, 0.0), (500000, 0.05), (1000000, 0.20), (math.inf, 0.30)]
OLD_SLABS_60 = [(300000, 0.0), (500000, 0.05), (1000000, 0.20), (math.inf, 0.30)]      # resident, 60 to 79
OLD_SLABS_80 = [(500000, 0.0), (1000000, 0.20), (math.inf, 0.30)]                      # resident, 80 or more
# new regime (section 115BAC) slabs: (up to, rate)
NEW_2020 = [(250000, 0.0), (500000, 0.05), (750000, 0.10), (1000000, 0.15), (1250000, 0.20), (1500000, 0.25), (math.inf, 0.30)]
NEW_2023 = [(300000, 0.0), (600000, 0.05), (900000, 0.10), (1200000, 0.15), (1500000, 0.20), (math.inf, 0.30)]
NEW_2024 = [(300000, 0.0), (700000, 0.05), (1000000, 0.10), (1200000, 0.15), (1500000, 0.20), (math.inf, 0.30)]
NEW_2025 = [(400000, 0.0), (800000, 0.05), (1200000, 0.10), (1600000, 0.15), (2000000, 0.20), (2400000, 0.25), (math.inf, 0.30)]
SURCHARGE = [(50000000, 0.37), (20000000, 0.25), (10000000, 0.15), (5000000, 0.10)]     # above, rate
NRI_TDS = "TDS on NRI sales is deducted by the broker; this estimate does not reconcile TDS."
# the Income-tax Act, 2025 renumbers the sections from tax year 2026-27 (FY 2026-27); the rules themselves are the same
NEW_SECTIONS = {"111A": "196", "112A": "198", "87A": "156", "115BAC": "202", "139": "263", "234B": "424", "234C": "425"}
NEW_ACT_NOTE = ("From 1 April 2026 the Income-tax Act, 2025 replaces the 1961 Act and renumbers its sections: "
                + ", ".join(f"{o} is now {n}" for o, n in NEW_SECTIONS.items()) + ". The rules used here are the same; a section not listed keeps "
                "its 1961 Act number here.")

# where each year's rules were checked; a year missing from here shows "rules for this year not yet confirmed"
YEAR_SOURCES = {
    2020: "https://www.indiabudget.gov.in/budget2020-21/doc/memo.pdf (Finance Act 2020: section 115BAC brought in, "
          "new slabs in 2.5 lakh steps; 87A ₹12,500 up to ₹5 lakh from Finance Act 2019; surcharge 37% above ₹5 crore)",
    2021: "https://www.indiabudget.gov.in/budget2021-22/doc/memo.pdf (Finance Act 2021: rates as FY 2020-21)",
    2022: "https://www.indiabudget.gov.in/budget2022-23/doc/memo.pdf (Finance Act 2022: rates as FY 2020-21)",
    2023: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1895286 (Budget 2023-24: new regime default, 3 lakh steps, "
          "87A up to ₹7 lakh, standard deduction ₹50,000 in the new regime, top surcharge 25% in it)",
    2024: "https://www.indiabudget.gov.in/budget2024-25/doc/Budget_Speech.pdf and "
          "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2036604 (Budget July 2024: new slabs, standard deduction "
          "₹75,000; 111A 20% and 112A 12.5% from 23 July 2024, exemption ₹1.25 lakh for the whole FY 2024-25)",
    2025: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2098406 and "
          "https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1 (Budget 2025-26: 4 lakh steps "
          "to ₹24 lakh, 87A ₹60,000 up to ₹12 lakh, not against special-rate income)",
    2026: "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2221458 and https://www.indiabudget.gov.in/doc/memo.pdf "
          "(Budget 2026-27, Finance Act 2026: no change to slabs, rebate, surcharge or the 111A and 112A rates; the "
          "Income-tax Act, 2025 applies from 1 April 2026)",
}


def rules(fy: int, regime: str, age: str = "below60", resident: bool = True) -> dict | None:
    """The year's slabs, standard deduction, 87A rebate and surcharge cap for a regime, age band and residency, or
    None for a year not covered. `rebate_special`: whether the rebate can be used against tax on 111A gains (never
    112A). `bel_on_gains`: whether the unused basic exemption can be set against 111A and 112A gains."""
    r = _rules(fy, regime, age if resident else "below60")
    if r is None:
        return None
    if not resident:                  # section 87A and the 111A/112A provisos are for residents only
        r = {**r, "rebate_limit": 0, "rebate_max": 0, "marginal": False}
    return {**r, "bel_on_gains": resident, "confirmed": fy in YEAR_SOURCES, "source": YEAR_SOURCES.get(fy)}


def _rules(fy: int, regime: str, age: str) -> dict | None:
    if not FIRST_FY <= fy <= LAST_FY:
        return None
    if regime == "old":              # the higher limits are for resident senior and super senior citizens
        slabs = OLD_SLABS_80 if age == "80plus" else OLD_SLABS_60 if age == "60to79" else OLD_SLABS
        return {"slabs": slabs, "std": 50000, "rebate_limit": 500000, "rebate_max": 12500, "marginal": False,
                "rebate_special": True, "sc_cap": 0.37, "deductions": True}
    if fy >= 2025:                    # Budget 2025 (FY 2026-27: no slab change)
        return {"slabs": NEW_2025, "std": 75000, "rebate_limit": 1200000, "rebate_max": 60000, "marginal": True,
                "rebate_special": False, "sc_cap": 0.25, "deductions": False}
    if fy == 2024:                    # Budget July 2024
        return {"slabs": NEW_2024, "std": 75000, "rebate_limit": 700000, "rebate_max": 25000, "marginal": True,
                "rebate_special": True, "sc_cap": 0.25, "deductions": False}
    if fy == 2023:                    # Budget 2023: the new regime became the default
        return {"slabs": NEW_2023, "std": 50000, "rebate_limit": 700000, "rebate_max": 25000, "marginal": True,
                "rebate_special": True, "sc_cap": 0.25, "deductions": False}
    return {"slabs": NEW_2020, "std": 0, "rebate_limit": 500000, "rebate_max": 12500, "marginal": False,
            "rebate_special": True, "sc_cap": 0.37, "deductions": False}


def slab_tax(income: float, slabs: list[tuple[float, float]]) -> float:
    """Tax on income at the slab rates."""
    tax, low = 0.0, 0.0
    for top, rate in slabs:
        if income <= low:
            break
        tax += (min(income, top) - low) * rate
        low = top
    return tax


def basic_exemption(slabs: list[tuple[float, float]]) -> float:
    return slabs[0][0] if slabs[0][1] == 0 else 0.0


def surcharge_rate(total: float, special: float, cap: float) -> float:
    """The surcharge rate on the slab part: by total income, but the 25% and 37% rates only when income other than
    111A and 112A gains and dividends (`special`) is itself over ₹2 crore and ₹5 crore."""
    for above, rate in SURCHARGE:
        rate = min(rate, cap)
        if total > above and (above < 20000000 or total - special > above):
            return rate
    return 0.0


# ---------- the user's inputs ----------
def _key(uid: str) -> str:
    return f"{KEY}{uid}"


def default_inputs() -> dict:
    return {"regime": "new", "other": 0.0, "salary": None, "deductions": 0.0, "age": "below60", "resident": True, "saved": False}


def clean(v: dict | None) -> dict:
    """Inputs as stored, each one checked: an unknown regime is the new one, amounts are 0 or more and capped, an
    unknown age band is below 60 and anything but an explicit false is resident."""
    v = v if isinstance(v, dict) else {}

    def amount(x, none_ok=False):
        if x is None and none_ok:
            return None
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x < 0:
            return None if none_ok else 0.0
        return round(min(float(x), MAX_AMOUNT), 2)
    other = amount(v.get("other"))
    salary = amount(v.get("salary"), none_ok=True)
    return {"regime": "old" if v.get("regime") == "old" else "new", "other": other,
            "salary": None if salary is None else min(salary, other), "deductions": amount(v.get("deductions")),
            "age": v.get("age") if v.get("age") in AGES else "below60", "resident": v.get("resident") is not False,
            "saved": bool(v.get("saved", True))}


def load_inputs(uid: str) -> dict[int, dict]:
    got = db.json_value(db.get_setting(_key(uid)), {})
    got = got if isinstance(got, dict) else {}
    out = {}
    for k, v in got.items():
        if str(k).isdigit() and 2000 <= int(k) <= 2100:
            out[int(k)] = clean(v)
    return out


def save_inputs(uid: str, fy: int, v: dict):
    allv = {str(k): x for k, x in load_inputs(uid).items()}
    allv[str(fy)] = {**clean(v), "saved": True}
    db.set_setting(_key(uid), json.dumps(allv, separators=(",", ":")))


def delete_inputs(uid: str):
    db.delete_setting(_key(uid))


# ---------- the estimate ----------
def money(v: float) -> str:
    from .tax_lots import money as m
    return m(v)


def _pct(r: float) -> str:
    return f"{r * 100:g}%"


def _base(normal: float, gains: dict[str, float], g_rates: dict[str, float], total: float, r: dict, div: float = 0.0) -> dict:
    """Slab tax, special-rate tax and the 87A rebate for one set of incomes (before surcharge and cess). `div`: the
    dividends within `normal`; their slab tax (the top of it) is `div_tax`."""
    gains = dict(gains)
    shortfall = max(0.0, basic_exemption(r["slabs"]) - normal) if r.get("bel_on_gains", True) else 0.0
    used_bel = {}
    for b in sorted(gains, key=lambda b: -g_rates[b]):     # the unused basic exemption against the highest rate first
        take = min(gains[b], shortfall)
        if take > 0:
            gains[b] -= take
            shortfall -= take
            used_bel[b] = take
    slab = slab_tax(normal, r["slabs"])
    div_tax = slab - slab_tax(normal - min(div, normal), r["slabs"])
    special = {b: gains[b] * g_rates[b] for b in gains}
    st_tax = sum(v for b, v in special.items() if b.startswith("st"))
    eligible = slab + (st_tax if r["rebate_special"] else 0.0)
    rebate = 0.0
    if r["rebate_limit"]:
        if total <= r["rebate_limit"]:
            rebate = min(eligible, r["rebate_max"])
        elif r["marginal"]:          # just over the limit: the tax it covers is at most the income over the limit
            rebate = max(0.0, eligible - (total - r["rebate_limit"]))
    rebate_slab = min(rebate, slab)
    return {"slab": slab, "special": special, "special_total": sum(special.values()), "rebate": rebate,
            "rebate_slab": rebate_slab, "used_bel": used_bel, "gains": gains, "div_tax": div_tax}


def uncapped_keys(fy: int) -> frozenset:
    """The gain buckets whose tax pays the full surcharge rate in `fy`: section 112 gains before FY 2022-23 (RC3M-008)."""
    return SEC112 if fy < SEC112_CAP_FY else frozenset()


def _with_surcharge(b: dict, total: float, special_income: float, cap: float, uncapped: float = 0.0) -> tuple[float, float, float]:
    """(tax before surcharge, surcharge, rate on the slab part). `special_income` includes dividends and leaves out
    gains whose tax isn't capped; `uncapped` is that tax (it pays the slab part's rate in full)."""
    rate = surcharge_rate(total, special_income, cap)
    tax_slab = b["slab"] - b["rebate_slab"]
    tax_div = min(b.get("div_tax", 0.0), tax_slab)
    tax_special = b["special_total"] - (b["rebate"] - b["rebate_slab"])
    sc = (tax_slab - tax_div) * rate + (tax_div + tax_special - uncapped) * min(rate, SPECIAL_SC_CAP) + uncapped * rate
    return tax_slab + tax_special, sc, rate


def round10(v: float) -> float:
    """Sections 288A and 288B: paise dropped, then to the nearest ₹10, a last figure of 5 or more going up."""
    n = math.floor(max(0.0, v) + 1e-6)
    return float(n - n % 10 + (10 if n % 10 >= 5 else 0))


def estimate(fy: int, inputs: dict, buckets: list[dict], intraday: float, business: float,
             dividends: float = 0.0, slab_gains: float = 0.0, brought: list[dict] | None = None, _bump: float = 0.0) -> dict:
    """The year's total tax estimate.

    `buckets` are the capital gains year's buckets (key, rate, after_setoff, exempt, taxable); `intraday` the
    speculative profit or loss; `business` the F&O, commodity and currency profit or loss after charges;
    `dividends` the year's dividend income (income from other sources, at slab rates, surcharge capped at 15%), when the user includes it; `slab_gains` other short-term
    gains taxed at slab rates, already set off (the report sends ETF and gold bond gains as the st_unit bucket instead); `brought` earlier years'
    intraday and business losses still carried ({fy, kind "speculative"/"business", amt}). Returns the steps in plain words, a breakdown table and
    the total. `rounded` is the return's own rounding (DH-004): total income to the nearest ₹10 (section 288A), the tax
    on it again to the nearest ₹10 (section 288B); `_bump` is that rounding's change to slab income, for the second pass."""
    given = (buckets, intraday, business, dividends, slab_gains, brought)
    v = clean(inputs)
    r = rules(fy, v["regime"], v["age"], v["resident"])
    if r is None:
        return {"available": False, "regime": v["regime"], "inputs": v,
                "reason": f"The total tax estimate covers FY {FIRST_FY}-{str(FIRST_FY + 1)[2:]} to FY {LAST_FY}-{str(LAST_FY + 1)[2:]}."}
    steps: list[str] = []
    lines: list[dict] = []
    notes: list[str] = []
    if not r["confirmed"]:
        notes.append(f"Rules for this year not yet confirmed: the FY {fy}-{str(fy + 1)[2:]} figures repeat the year before "
                     "until they are checked against the Finance Act.")
    if fy >= 2026:
        notes.append(NEW_ACT_NOTE)
    who = f"{'Resident' if v['resident'] else 'Non-resident'} individual, aged {AGE_NAMES[v['age']]}"
    bel = basic_exemption(r["slabs"])
    if v["regime"] == "old":
        steps.append(f"{who}: the old regime's basic exemption is {money(bel)}"
                     + ("." if v["resident"] or v["age"] == "below60" else " (the higher limits from 60 are for residents only)."))
    else:
        steps.append(f"{who}: the new regime's slabs are the same at every age, with {money(bel)} not taxed.")
    if not v["resident"]:
        steps.append("Non-resident: no section 87A rebate, and the unused basic exemption can't be set against share "
                     "gains taxed under sections 111A and 112A. Surcharge and cess apply as usual.")
        notes.append(NRI_TDS)

    def line(label, amount, kind="amount"):
        lines.append({"label": label, "amount": round(amount, 2), "kind": kind})

    salary = v["other"] if v["salary"] is None else v["salary"]
    rest = max(0.0, v["other"] - salary) + max(0.0, slab_gains)
    std = min(r["std"], salary)
    if v["other"]:
        steps.append(f"Other income you entered: {money(v['other'])}" + (f", of which {money(salary)} is salary or pension." if salary else ", none of it salary.")
                     + (" All of it is taken as salary, as you didn't say how much is." if v["salary"] is None and salary else ""))
    div = max(0.0, min(float(dividends or 0.0), MAX_AMOUNT)) if isinstance(dividends, (int, float)) and math.isfinite(dividends) else 0.0
    if div:
        rest += div
        steps.append(f"Dividends of {money(div)} are income from other sources, taxed at your slab rate (from Tax tools, where they can be left out).")
    if slab_gains > 0:
        steps.append(f"Short-term gains on ETFs and gold bonds taxed at slab rates: {money(slab_gains)}.")
    if std:
        steps.append(f"Standard deduction of {money(std)} on salary ({v['regime']} regime, {money(r['std'])} at most).")

    # mutual fund gains taxed at the slab rate (money_mf.py) are slab income, not special-rate gains
    slab_mf = sum(max(0.0, b.get("taxable") or 0.0) for b in buckets if b.get("slab") and b["key"] not in ("st_us", "st_unit"))
    slab_us = sum(max(0.0, b.get("taxable") or 0.0) for b in buckets if b.get("slab") and b["key"] == "st_us")
    slab_unit = sum(max(0.0, b.get("taxable") or 0.0) for b in buckets if b.get("slab") and b["key"] == "st_unit")
    slab_cg = slab_mf + slab_us + slab_unit
    buckets = [b for b in buckets if not b.get("slab")]
    if slab_mf:
        steps.append(f"Mutual fund gains taxed at your slab rate (debt funds and the like, after set-off): {money(slab_mf)}, "
                     "added to the income taxed at slab rates.")
    if slab_us:
        steps.append(f"Short-term gains on foreign shares (held 24 months or less), after set-off: {money(slab_us)}, "
                     "added to the income taxed at slab rates.")
    if slab_unit:
        steps.append(f"Short-term gains on ETFs and gold bonds taxed at slab rates, after set-off: {money(slab_unit)}, "
                     "added to the income taxed at slab rates.")
    rest += slab_cg
    g_rates = {b["key"]: b["rate"] for b in buckets}
    lt_exempt: dict[str, float] = {}
    taxable: dict[str, float] = {}
    for b in buckets:                  # buckets that share a key (fund and ETF gains at 12.5%) add up
        lt_exempt[b["key"]] = lt_exempt.get(b["key"], 0.0) + (b.get("exempt") or 0.0)
        taxable[b["key"]] = taxable.get(b["key"], 0.0) + max(0.0, b.get("taxable") or 0.0)

    spec = intraday
    spec_cf = 0.0
    if spec < 0:
        spec_cf = -spec
        spec = 0.0
        steps.append(f"Intraday (speculative) loss of {money(spec_cf)}: it can only be set off against speculative "
                     "income, and there's none this year, so it is carried forward (up to 4 years).")
    elif spec > 0:
        steps.append(f"Intraday (speculative) profit of {money(spec)} is business income, taxed at your slab rate.")

    biz = business
    biz_cf = 0.0
    cyla: list[dict] = []          # this year's business loss set off against other heads (Schedule CYLA in the ITR export, DH-011)
    if biz > 0:
        steps.append(f"F&O, commodity and currency profit after charges, {money(biz)}, is non-speculative business income, taxed at your slab rate.")
    elif biz < 0:
        loss = -biz
        steps.append(f"F&O, commodity and currency loss after charges: {money(loss)}. It can be set off against any "
                     "income this year except salary, and what's left is carried forward (up to 8 years, against business income only).")
        take = min(spec, loss)
        if take > 0:
            spec -= take
            loss -= take
            steps.append(f"{money(take)} of it set off against the intraday profit.")
            cyla.append({"against": "Intraday (speculative) profit", "amount": round(take, 2)})
        take = min(rest, loss)
        if take > 0:
            rest -= take
            loss -= take
            steps.append(f"{money(take)} of it set off against your other income that isn't salary.")
            cyla.append({"against": "Other income that isn't salary", "amount": round(take, 2)})
        for b in sorted(taxable, key=lambda b: -g_rates[b]):
            take = min(taxable[b], loss)
            if take > 0:
                taxable[b] -= take
                loss -= take
                steps.append(f"{money(take)} of it set off against taxable {'short' if b.startswith('st') else 'long'}-term gains at {_pct(g_rates[b])}.")
                cyla.append({"against": f"{'Short' if b.startswith('st') else 'Long'}-term capital gains at {_pct(g_rates[b])}", "amount": round(take, 2)})
        for b in lt_exempt:            # then against the exempt part of long-term gains (no tax saved there)
            take = min(lt_exempt[b], loss)
            if take > 0:
                lt_exempt[b] -= take
                loss -= take
                steps.append(f"{money(take)} of it set off against long-term gains within the exemption.")
                cyla.append({"against": "Long-term capital gains within the exemption", "amount": round(take, 2)})
        biz_cf = loss
        if loss > 0:
            steps.append(f"{money(loss)} of business loss is left to carry forward.")
        biz = 0.0

    # losses brought forward, after this year's own: intraday only against intraday profit, business against either
    bf, spec_bf, biz_bf = [], 0.0, 0.0
    for p in sorted(brought or [], key=lambda p: (p["fy"], p["kind"] != "speculative")):
        left = p["amt"]
        if p["kind"] == "business":
            take = min(biz, left)
            biz -= take
            left -= take
        take = min(spec, left)
        spec -= take
        left -= take
        used = p["amt"] - left
        what = "intraday (speculative) loss" if p["kind"] == "speculative" else "F&O, commodity and currency (business) loss"
        src = f" (from your filed return for FY {p['filed']}-{str(p['filed'] + 1)[2:]})" if p.get("filed") is not None else ""
        steps.append(f"Brought forward from FY {p['fy']}-{str(p['fy'] + 1)[2:]}{src}: {what} of {money(p['amt'])}, {money(used)} of it "
                     f"set off against this year's {'intraday profit' if p['kind'] == 'speculative' else 'business income'}"
                     + (f", {money(left)} still carried forward." if left > 0.005 else "."))
        if p["kind"] == "speculative":
            spec_bf += used
        else:
            biz_bf += used
        bf.append({**p, "used": round(used, 2), "left": round(left, 2)})

    normal_gross = salary - std + rest + spec + biz
    ded = min(v["deductions"], normal_gross) if r["deductions"] else 0.0
    if r["deductions"] and v["deductions"]:
        steps.append(f"Deductions you entered (80C and the like): {money(ded)} taken off income taxed at slab rates"
                     + (" (no more than that income)." if ded < v["deductions"] else ".")
                     + " They can't reduce share gains taxed at special rates.")
    elif v["deductions"] and not r["deductions"]:
        steps.append("The new regime allows almost no deductions, so the deductions you entered aren't used.")
    normal = max(0.0, normal_gross - ded) + _bump
    div_left = min(div, normal)           # dividends in slab income (surcharge on their tax capped at 15%)
    special_income = sum(taxable.values())
    unc = uncapped_keys(fy)             # section 112 gains before FY 2022-23: no 15% cap on their surcharge (RC3M-008)
    capped_income = sum(v for k, v in taxable.items() if k not in unc)

    def unc_tax(bb: dict) -> float:
        return sum(t for k, t in bb["special"].items() if k in unc)
    total = normal + special_income + sum(lt_exempt.values())
    steps.append(f"Income taxed at slab rates: {money(normal)}. Share gains taxed at special rates: {money(special_income)}"
                 + (f" (plus {money(sum(lt_exempt.values()))} of long-term gains within the exemption)" if sum(lt_exempt.values()) > 0.5 else "")
                 + f". Total income: {money(total)}.")

    b = _base(normal, taxable, g_rates, total, r, div_left)
    if not v["resident"] and special_income > 0 and normal < bel:
        steps.append(f"Slab income is below the {money(bel)} basic exemption limit, but as a non-resident the unused part "
                     "can't be used against share gains, so they are taxed in full.")
    for k, take in b["used_bel"].items():
        steps.append(f"Slab income is below the {money(basic_exemption(r['slabs']))} basic exemption limit, so {money(take)} of the "
                     f"gains at {_pct(g_rates[k])} is not taxed (the unused limit can be used against them).")
    steps.append(f"Slab tax on {money(normal)}: {money(b['slab'])}. Tax on share gains at special rates: {money(b['special_total'])}.")
    if b["rebate"] > 0:
        what = "slab tax" if not r["rebate_special"] or b["rebate"] <= b["slab"] else "slab tax and short-term gains tax"
        if total <= r["rebate_limit"]:
            steps.append(f"Section 87A rebate: total income is {money(r['rebate_limit'])} or less, so {money(b['rebate'])} of the "
                         f"{what} is not payable (up to {money(r['rebate_max'])}).")
        else:
            steps.append(f"Section 87A marginal relief: total income is just over {money(r['rebate_limit'])}, so the {what} is cut "
                         f"to the income over that limit ({money(b['rebate'])} less).")
    if r["rebate_limit"] and not r["rebate_special"] and b["special_total"] > 0 and total <= r["rebate_limit"] + 100000:
        steps.append("From FY 2025-26 under the new regime, the 87A rebate can't be used against tax on share gains at special rates.")
    elif b["special"] and any(k.startswith("lt") and t > 0 for k, t in b["special"].items()) and r["rebate_limit"] and total <= r["rebate_limit"]:
        steps.append("The 87A rebate can't be used against tax on long-term gains (section 112A).")

    tax, sc, rate = _with_surcharge(b, total, capped_income + div_left, r["sc_cap"], unc_tax(b))
    relief = 0.0
    for above, _ in SURCHARGE:           # marginal relief: just over a threshold, the extra tax is at most the extra income
        above_rate = surcharge_rate(above, min(capped_income + div_left, above), r["sc_cap"])
        if total > above and rate > above_rate:
            cut = total - above
            n2 = max(0.0, normal - cut)
            left = cut - (normal - n2)
            g2 = dict(taxable)
            for k in sorted(g2, key=lambda k: -g_rates[k]):
                take = min(g2[k], left)
                g2[k] -= take
                left -= take
            d2 = min(div_left, n2)
            b2 = _base(n2, g2, g_rates, above, r, d2)
            t2, sc2, _ = _with_surcharge(b2, above, sum(v for k, v in g2.items() if k not in unc) + d2, r["sc_cap"], unc_tax(b2))
            relief = max(0.0, (tax + sc) - (t2 + sc2 + cut))
            relief = min(relief, sc)
            break
    if sc > 0:
        ut = unc_tax(b)
        capped = [w for w, on in (("the tax on dividends", rate > SPECIAL_SC_CAP and b["div_tax"] > 0), ("the special-rate tax", b["special_total"] - ut > 0.005)) if on]
        pieces = [f"{_pct(rate)} on the {'other ' if capped and capped[0] == 'the tax on dividends' else ''}slab tax"]
        if capped:
            pieces.append(f"{_pct(min(rate, SPECIAL_SC_CAP))} on {' and '.join(capped)}")
        if ut > 0.005 and rate > SPECIAL_SC_CAP:
            pieces.append(f"{_pct(rate)} on the tax on section 112 gains (the 15% cap on those starts in FY 2022-23)")
        steps.append("Surcharge: " + ", ".join(pieces[:-1]) + (" and " if len(pieces) > 1 else "") + pieces[-1]
                     + f" as total income is over {money(next(a for a, _ in SURCHARGE if total > a))}: {money(sc)}"
                     + (f", less marginal relief of {money(relief)}" if relief > 0.5 else "") + ".")
    before_cess = tax + sc - relief
    cess = before_cess * CESS
    final = before_cess + cess
    steps.append(f"Health and education cess at 4%: {money(cess)}. Estimated total tax: {money(final)}.")
    # the return rounds total income to ₹10 and works the tax out on that, then rounds the tax (DH-004: the export's
    # ₹2,13,00,765 and ₹77,61,298 against the portal's ₹2,13,00,770 and ₹77,61,300); the rounding goes on slab income
    rounded = None
    if not _bump:
        inc10 = round10(total)
        tax_on = final
        if abs(inc10 - total) > 0.004 and normal + inc10 - total >= 0:
            tax_on = estimate(fy, inputs, *given, _bump=inc10 - total)["total"]
        rounded = {"income": inc10, "tax": round10(tax_on)}
        steps.append(f"As the return rounds them: total income {money(inc10)} (to the nearest ₹10, section 288A) and tax "
                     f"{money(rounded['tax'])} (section 288B).")

    # each source's share: the special-rate tax is the gains'; the slab tax is split by each source's slab income
    special_after = b["special_total"] - (b["rebate"] - b["rebate_slab"])
    ut = unc_tax(b)
    sc_special = (special_after - ut) * min(rate, SPECIAL_SC_CAP) + ut * rate
    rel_special = relief * (sc_special / sc) if sc else 0.0
    cg_tax = (special_after + sc_special - rel_special) * (1 + CESS)
    slab_total = max(0.0, final - cg_tax)
    slab_left = min(slab_cg, rest)        # what's left of the slab-rate fund gains after any business loss set-off
    # Release 225: each capital gains bucket after this year's business loss and before the section 112A exemption, as Schedules CYLA and BFLA
    # carry it (money_itr.t_cg_periods: Schedule CG Table F has to add up to these)
    left_share = slab_left / slab_cg if slab_cg > 0 else 0.0
    cg_after = {k: round(taxable[k] + lt_exempt.get(k, 0.0), 2) for k in taxable}
    for x in given[0]:
        if x.get("slab"):
            cg_after[x["key"]] = round(cg_after.get(x["key"], 0.0) + max(0.0, x.get("taxable") or 0.0) * left_share, 2)
    shares = {"other": max(0.0, salary - std + rest - slab_left), "intraday": spec, "fno": biz, "slab_gains": slab_left}
    whole = sum(shares.values())
    parts = {"capital_gains": round(cg_tax, 2)}
    for k, s in shares.items():
        parts[k] = round(slab_total * s / whole, 2) if whole > 0 else 0.0
    parts["capital_gains"] = round(parts["capital_gains"] + parts.pop("slab_gains"), 2)

    line("Other income (salary, interest and the like)", v["other"])
    if div:
        line("Dividends (income from other sources)", div)
    if std:
        line("Less standard deduction", -std)
    if slab_gains > 0:
        line("Non-equity short-term gains at slab rates (ETFs, gold bonds)", slab_gains)
    line("Intraday (speculative) profit or loss", intraday)
    line("F&O, commodity and currency profit or loss, after charges", business)
    if spec_bf:
        line("Less intraday loss brought forward", -spec_bf)
    if biz_bf:
        line("Less business loss brought forward", -biz_bf)
    if slab_mf:
        line("Mutual fund gains taxed at slab rates", slab_mf)
    if slab_us:
        line("Foreign share gains taxed at slab rates", slab_us)
    if slab_unit:
        line("Non-equity short-term gains at slab rates (ETFs, gold bonds), after set-off", slab_unit)
    if spec_cf:
        line("Intraday loss carried forward (not set off this year)", spec_cf, "note")
    if biz_cf:
        line("Business loss carried forward (not set off this year)", biz_cf, "note")
    if ded:
        line("Less deductions (old regime)", -ded)
    line("Income taxed at slab rates", normal, "subtotal")
    line("Share gains taxed at special rates (after set-off and exemption)", special_income, "subtotal")
    # total income counts the long-term gains inside the exemption too: their own line, so the subtotals add up to it (DP2-011:
    # "Total income ₹1,98,000" under "Share gains ₹73,000" with nothing between)
    if sum(lt_exempt.values()) > 0.5:
        line("Long-term gains within the exemption (not taxed)", sum(lt_exempt.values()), "subtotal")
    line("Total income", total, "subtotal")
    # Release 236: every step that makes the answer has its line. The gains the unused basic exemption covers had none, so the rate times the gains
    # above never gave the tax under them
    for k, take in b["used_bel"].items():
        if take > 0.5:
            line(f"Gains at {_pct(g_rates[k])} not taxed: they use the rest of the {money(basic_exemption(r['slabs']))} basic exemption", -take, "note")
    at_rate: dict[float, float] = {}
    for k, left in b["gains"].items():
        at_rate[g_rates[k]] = at_rate.get(g_rates[k], 0.0) + left
    for g, left in sorted(at_rate.items(), reverse=True):
        if left > 0.5:
            line(f"Gains taxed at {_pct(g)}", left, "note")
    line("Slab tax", b["slab"], "tax")
    line("Tax on share gains at special rates", b["special_total"], "tax")
    if b["rebate"]:
        line("Less section 87A rebate", -b["rebate"], "tax")
    if sc:
        line(f"Surcharge ({_pct(rate)})", sc, "tax")
    if relief > 0.5:
        line("Less marginal relief on surcharge", -relief, "tax")
    line("Cess (4%)", cess, "tax")
    line("Estimated total tax", final, "total")
    if rounded:
        line("Total income, rounded to the nearest ₹10 (section 288A)", rounded["income"], "rounded")
        line("Tax on it, rounded to the nearest ₹10 (section 288B)", rounded["tax"], "rounded")
    return {"available": True, "regime": v["regime"], "inputs": v, "total": round(final, 2), "parts": parts, "rounded": rounded,
            "slab_tax": round(b["slab"], 2), "special_tax": round(b["special_total"], 2), "rebate": round(b["rebate"], 2),
            "surcharge": round(sc - relief, 2), "surcharge_rate": rate, "cess": round(cess, 2),
            "income": {"normal": round(normal, 2), "special": round(special_income, 2), "total": round(total, 2),
                       "salary": round(salary, 2), "standard_deduction": round(std, 2), "deductions": round(ded, 2),
                       "dividends": round(div, 2),
                       # the F&O and intraday lines the Money home shows beside the total (R6O-014)
                       "business": round(business, 2), "intraday": round(intraday, 2)},
            "carry_forward": {"speculative": round(spec_cf, 2), "business": round(biz_cf, 2)}, "brought_forward": bf, "set_off": cyla, "cg_after": cg_after,
            "steps": steps, "lines": lines, "notes": notes, "confirmed": r["confirmed"], "source": r["source"],
            # the 2025 Act's numbers for the sections it renumbers, so the page names each section one way from FY 2026-27 (LIVE9B-018)
            "sections": dict(NEW_SECTIONS) if fy >= 2026 else None}


# ---------- returns and audit, facts only ----------
CRORE = 1e7


def _crore(v: float) -> str:
    return f"₹{v / CRORE:,.1f} crore".replace(".0 crore", " crore")


def audit_applies(fy: int, turnover: float, has_business: bool) -> bool:
    """Whether a tax audit certainly applies: business income and turnover above section 44AB's higher limit (the same test
    audit_fact words as "a tax audit applies"). Between ₹1 crore and the limit it depends on cash receipts, so it isn't assumed."""
    high = 10 * CRORE if fy >= 2020 else 5 * CRORE if fy == 2019 else CRORE
    return bool(has_business and turnover and turnover > high)


def audit_fact(fy: int, turnover: float, has_business: bool) -> str | None:
    """Where the year's turnover stands against section 44AB's limits, as a fact (the owner's FY 2025-26: Rs39.7 crore
    of F&O turnover, past the Rs10 crore limit, while no page said so). None below Rs1 crore or with no business income."""
    if not has_business or not turnover or turnover <= CRORE:
        return None
    high = 10 * CRORE if fy >= 2020 else 5 * CRORE if fy == 2019 else CRORE
    if turnover > high:
        # DH-002: above the higher limit section 44AB applies whatever the cash share (audit_applies says the same), so
        # the fact is firm, with the audit report's date and the penalty, not "usually" and a note about cash
        return (f"Turnover of {_crore(turnover)} is above {_crore(high)}, the higher limit in section 44AB: a tax audit applies. "
                f"{tax_due.audit_dates(fy)} {tax_due.PENALTY_271B}")
    return (f"Turnover of {_crore(turnover)} is above ₹1 crore: section 44AB requires a tax audit unless cash receipts "
            f"and cash payments were each no more than 5% of the total, when the limit is {_crore(high)}.")


def filing_facts(fy: int, turnover: float, has_business: bool) -> list[str]:
    """What the law says about the return form and tax audit, for a year with business income."""
    if not has_business:
        return []
    out = ["Intraday, F&O, commodity and currency trading results are business income. Individuals with business "
           "income file ITR-3 (ITR-4 is only for the presumptive scheme).",
           f"Turnover worked out from your files (the total of profits and losses, trade by trade): {money(turnover)}."]
    mine = audit_fact(fy, turnover, has_business)
    if mine:
        out.append(mine)
    if fy >= 2020:
        out.append("Tax audit (section 44AB): needed when turnover is over ₹1 crore, or over ₹10 crore when cash "
                   "receipts and cash payments are each no more than 5% of the total (the ₹10 crore limit applies "
                   "from FY 2020-21; it was ₹5 crore in FY 2019-20).")
    else:
        out.append("Tax audit (section 44AB): needed when turnover is over ₹1 crore (₹5 crore from FY 2019-20 when "
                   "cash transactions are no more than 5%).")
    out.append("Under the presumptive scheme (section 44AD), a business that declares profit below 6% of turnover, or "
               "a loss, with total income above the basic exemption limit can also need an audit, depending on the "
               "years it opted in or out.")
    # the dates with the CBDT's extensions, from the one table every page reads (DH-001: "31 October with an audit,
    # unless extended" a month after CBDT moved it to 21 November)
    out.append(tax_due.return_dates(fy))
    if fy >= 2025:                    # Finance Act 2026 (section 139(5); section 263 of the 2025 Act)
        out.append(f"A revised return can be filed until {tax_due.day(tax_due.revise_by(fy))}; revising after "
                   f"{tax_due.day(tax_due.belated(fy))} carries a fee (₹1,000, or ₹5,000 when total income is over ₹5 lakh).")
    if fy >= 2026:
        out.append(NEW_ACT_NOTE)
    return out
