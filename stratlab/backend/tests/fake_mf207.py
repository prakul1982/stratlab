"""feat207mf: the mutual fund sources answered from tests/fixtures/mf207 (trimmed real copies of December 2026's files), for the
tests and the browser tests' fake world."""
import json
import re
from pathlib import Path

from app import mf_portfolio as P

FIX = Path(__file__).parent / "fixtures" / "mf207"
# the NSE symbols of the companies the trimmed portfolios hold that the fake world's company pages use
ISINS = {"HDFCBANK": "INE040A01034", "ICICIBANK": "INE090A01021", "RELIANCE": "INE002A01018", "ITC": "INE154A01025",
         "INFY": "INE009A01021", "TCS": "INE467B01029", "AXISBANK": "INE238A01034", "KOTAKBANK": "INE237A01036"}
SYMBOLS = {v: k for k, v in ISINS.items()}


def answer(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def post(path: str, body):
    """AMFI's fund performance service."""
    if path == "fundperformancefilters":
        return answer("perf_filters.json")
    if path == "getsubcategory":
        return {"validationStatus": "SUCCESS", "validationMsg": "SUCCESS", "data": answer("perf_subs.json").get(str(body["category"]), [])}
    if path == "fundperformance":
        rows = answer("perf_rows.json").get(f"{body['category']}:{body['subCategory']}", [])
        return {"validationStatus": "SUCCESS", "validationMsg": "SUCCESS", "data": rows}
    raise ValueError(path)


def fetch(url: str, payload=None) -> bytes:
    """A fund house's portfolio page or one of its monthly files."""
    for src, cfg in P.SOURCES.items():
        if url == cfg["page"]:
            return (FIX / f"{src}_page.html").read_bytes()
    m = re.search(r"(dsp|tatamutualfund|ppfas).*?(october|november)", url, re.I)
    if not m:
        raise ValueError(url)
    src = {"dsp": "dsp", "tatamutualfund": "tata", "ppfas": "ppfas"}[m.group(1).lower()]
    day = "2026-10-31" if m.group(2).lower() == "october" else "2026-11-30"
    return (FIX / f"{src}_{day}.{'zip' if src == 'dsp' else 'xlsx'}").read_bytes()


def master() -> str:
    return (FIX / "schemedata.csv").read_text()


def navall() -> str:
    return (FIX / "navall.txt").read_text()


def with_old_nav(old: str) -> str:
    """The fake world's own NAV file (the old layout, with made-up funds) with these funds' rows added in the same layout: the plan and
    option written into the name, as the file did before its Plan and Option columns."""
    out = [old.rstrip("\n"), ""]
    for line in navall().splitlines()[1:]:
        f = line.split(";")
        if len(f) == 8 and f[0].isdigit():
            name = " - ".join(x for x in (f[3], f[4], f[5]) if x)
            out.append(";".join([f[0], f[1], f[2], name, f[6], f[7]]))
        else:
            out.append(line)
    return "\n".join(out) + "\n"
