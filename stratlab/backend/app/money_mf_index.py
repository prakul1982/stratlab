"""Mutual funds in Money, each beside its own index (web246): the published yearly return of the scheme's own plan, of the index its
fund house measures it against, and the plain average of the funds of its kind, over 1, 3, 5 and 10 years.

Nothing here is worked out from the person's money: the figures are the industry body's fund performance table, as the fund pages
show it (mf_schemes), looked up for the schemes kept with the account. A scheme not in the table says so by its absence."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from . import family
from . import mf_schemes as schemes
from . import money_mf as mf
from . import money_mf_nav as navs
from .responses import ok

METHOD = ("Each scheme's yearly return is the published one of its own plan, direct or regular, and its index is the one its fund house reports against. "
          "Both are the fund's own record over the period, whatever dates you bought on; your own yearly return is the XIRR beside it. "
          "Over one year the return is for the year; over longer it is compounded a year.")


def _find(fs: dict, by_code: dict, by_isin: dict, s: dict, rec: dict | None) -> dict | None:
    """The fund a kept scheme is a plan of: by its code in the daily NAV file, then its ISIN, then its name."""
    if rec and rec.get("code") in by_code:
        return by_code[rec["code"]]
    if s.get("isin") and s["isin"] in by_isin:
        return by_isin[s["isin"]]
    fid = fs["by_key"].get(schemes.fund_key((s.get("name") or "").split(" - ")[0]))
    return fs["by_id"].get(fid) if fid else None


def benchmarks(uid: str) -> dict:
    """{scheme key: its fund's page, plan, index and, per period, the scheme's return, the index's and its kind's average}."""
    data = mf.load(uid)
    if not data["schemes"]:
        return {"schemes": {}, "date": None, "reading": False, "method": METHOD}
    schemes.start()
    fs = schemes.funds()
    by_code = {p["code"]: f for f in fs["by_id"].values() for p in f["plans"]}
    by_isin = {i: f for f in fs["by_id"].values() for p in f["plans"] for i in p["isins"]}
    daily = navs.daily()
    averages: dict = {}
    out, dates = {}, []
    for s in data["schemes"]:
        rec = navs.find(daily, s.get("isin") or "", s.get("amfi") or "", s.get("name") or "")
        f = _find(fs, by_code, by_isin, s, rec)
        if not f:
            continue
        plan = next((p["plan"] for p in f["plans"] if rec and p["code"] == rec.get("code")), "") or schemes.plan_word({"name": s.get("name")})
        row = {"id": f["id"], "fund": f["name"], "plan": plan, "index": None, "returns": {}}
        # a name with neither word in it: which plan's return is meant isn't known, so none is shown
        if f["perf"] and plan:
            if f["sub"] not in averages:
                averages[f["sub"]] = schemes.category_average(fs, f["sub"])
            row["index"] = f["perf"][1] or None
            row["returns"] = {r["period"]: {"scheme": r[plan], "index": r["benchmark"], "kind": r[f"cat_{plan}"]}
                              for r in schemes.returns_table(f, averages[f["sub"]]) if r["period"] in schemes.PERIODS and r[plan] is not None}
            if f["perf"][4]:
                dates.append(f["perf"][4])
        out[s["k"]] = row
    return {"schemes": out, "date": max(dates) if dates else None, "reading": not fs["perf_at"], "method": METHOD}


router = APIRouter(prefix="/money/mutual-funds", tags=["money"])


@router.get("/benchmarks")
def mf_benchmarks(profile=Depends(family.family_profile)):
    """Each scheme kept beside the index it is measured against and the average of its kind, over 1, 3, 5 and 10 years (every plan)."""
    return ok(benchmarks(profile["id"]))
