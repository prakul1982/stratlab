"""r1c (theme engine rebuild, release 1, builder C): freeze every input of a golden theme into tests/golden/<slug>/inputs.json.gz.

    python -m tools.golden_capture [--source admin|public] [--only slug,slug] [--companies 30] [--base URL]

Two sources:
- admin (the plan's way, once deployed): GET /admin/theme-engine/golden-inputs (app/golden_inputs.py): the checked map, the kept dive, each
  member's stored page facts, quarters, index row, sector metrics, segments, the placement inputs, the primer and the business-update
  figures, as stored; then, as the public capture reads them (int163: so an admin capture holds everything a public one held), the stored
  company page (lean) of the 30 largest members and every company the review named (`companies`, `named`), and the business-update
  figures from the public route when the deployed admin route predates them.
- public (until then): what a signed-in GET reads: the library's name (/research/theme-library/suggest), the map (/research/sector), the
  dive (/research/theme-dive, never refresh), the business-update figures (IN), and the stored company page (lean) of the 30 largest members
  by revenue plus every company the review named (tests/golden/named.json): its quarters, shareholding, metrics, trend and description.

Politeness (production rules): GET only, one request at a time, at least GAP seconds apart, a 202 ("being worked out") waited for and asked
again, never refresh=true. The token comes from $STRATLAB_TOKEN or the command in $STRATLAB_TOKEN_CMD, read afresh for each request.
A capture larger than LIMIT bytes gzipped is trimmed of the dive's derived sections (kept: layers, companies, chain, checks) until it fits."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import pathlib
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden"
BASE = "https://stratlab-production-ca25.up.railway.app"
GAP = 2.5
LIMIT = 1_500_000
SCHEMA = "golden-inputs/1"
KEEP_COMPANY = ("symbol", "name", "industry", "facts", "market_cap", "quote", "range52", "metrics", "trend", "quarters", "shareholding",
                "about", "summary", "sources", "numbers_at", "bank", "as_of", "base_effects", "merger")

_last = [0.0]


def themes() -> list[dict]:
    return json.loads((GOLDEN / "themes.json").read_text())["themes"]


def token() -> str:
    if os.environ.get("STRATLAB_TOKEN"):
        return os.environ["STRATLAB_TOKEN"]
    cmd = os.environ.get("STRATLAB_TOKEN_CMD")
    if not cmd:
        sys.exit("set STRATLAB_TOKEN or STRATLAB_TOKEN_CMD")
    return subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=60).stdout.strip()


def _ctx():
    ca = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE")
    return ssl.create_default_context(cafile=ca) if ca and os.path.exists(ca) else ssl.create_default_context()


def get(base: str, path: str, params: dict, tries: int = 30, timeout: int = 900):
    """One polite GET: JSON back, or None on a 4xx. A 202 or a 429/5xx is waited for and asked again."""
    assert "refresh" not in params
    url = f"{base}{path}?{urllib.parse.urlencode(params)}"
    for i in range(tries):
        wait = GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token()}", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as resp:
                _last[0] = time.time()
                body = resp.read()
                if resp.status == 202:
                    print(f"  202 {path}: waiting", flush=True)
                    time.sleep(30)
                    continue
                return json.loads(body)
        except urllib.error.HTTPError as e:
            _last[0] = time.time()
            if e.code in (429, 500, 502, 503, 504):
                print(f"  {e.code} {path}: waiting", flush=True)
                time.sleep(20 + 10 * i)
                continue
            print(f"  {e.code} {path}: skipped", flush=True)
            return None
        except (urllib.error.URLError, TimeoutError) as e:
            _last[0] = time.time()
            print(f"  {type(e).__name__} {path}: again", flush=True)
            time.sleep(20)
    return None


def dive_companies(dive: dict | None) -> dict[str, dict]:
    """symbol -> its row in the dive (every layer's companies, the adjacent ones too)."""
    out: dict[str, dict] = {}
    for L in (dive or {}).get("layers") or []:
        for c in L.get("companies") or []:
            if isinstance(c, dict) and c.get("symbol"):
                out.setdefault(c["symbol"], {**c, "_layer": L.get("layer")})
    for c in (dive or {}).get("adjacent") or []:
        if isinstance(c, dict) and c.get("symbol"):
            out.setdefault(c["symbol"], {**c, "_adjacent": True})
    return out


def map_companies(m: dict | None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for v in ((m or {}).get("value_chain") or []) + ((m or {}).get("sub_themes") or []):
        for c in v.get("companies") or []:
            if isinstance(c, dict) and c.get("ticker"):
                out.setdefault(c["ticker"], {**c, "_layer": v.get("name") or v.get("layer")})
    return out


def norm(s: str) -> str:
    return "".join(ch for ch in str(s or "").lower() if ch.isalnum())


def named_symbols(names: list[str], rows: dict[str, dict]) -> dict[str, str]:
    """The review's names matched to symbols by name (a prefix match on letters and digits)."""
    out = {}
    for n in names:
        k = norm(n)
        hits = [s for s, c in rows.items() if norm(c.get("name")).startswith(k) or k == norm(s)]
        hits = hits or [s for s, c in rows.items() if k and k in norm(c.get("name"))]
        for s in hits[:2]:
            out[s] = n
    return out


def largest(rows: dict[str, dict], n: int) -> list[str]:
    def rev(c):
        try:
            return float(c.get("revenue") or 0) * float(c.get("fx") or 1)
        except (TypeError, ValueError):
            return 0.0
    return [s for s, _ in sorted(rows.items(), key=lambda kv: -rev(kv[1]))[:n]]


def company_pages(base: str, t: dict, m: dict | None, dive: dict | None, n_companies: int) -> tuple[dict, dict]:
    """({symbol: its stored company page (lean), the KEEP_COMPANY fields}, {symbol: the review's name}) for the n largest members of the
    dive by revenue and every company the review named (tests/golden/named.json), read through the public route one at a time."""
    r = t["region"]
    rows = dive_companies(dive)
    named = named_symbols(json.loads((GOLDEN / "named.json").read_text()).get(t["slug"]) or [], {**map_companies(m), **rows})
    want = list(dict.fromkeys(largest(rows, n_companies) + sorted(named)))
    companies = {}
    for i, s in enumerate(want):
        c = get(base, f"/research/company/{r}/{urllib.parse.quote(s)}", {"lean": "true"}, tries=4, timeout=120)
        companies[s] = {k: c.get(k) for k in KEEP_COMPANY if k in c} if isinstance(c, dict) else None
        if i % 10 == 9:
            print(f"  {i + 1}/{len(want)} companies", flush=True)
    return companies, named


def capture_public(base: str, t: dict, n_companies: int) -> dict | None:
    r = t["region"]
    name = t["q"]
    if not t.get("user_made"):
        sug = get(base, "/research/theme-library/suggest", {"q": t["q"], "region": r}) or {}
        items = sug.get("items") or []
        if not items:
            print(f"{t['slug']}: no library theme for {t['q']!r}")
            return None
        name = items[0]["name"]
    print(f"{t['slug']}: {name} ({r})", flush=True)
    m = get(base, "/research/sector", {"q": name, "region": r})
    for _ in range(20):                 # the map's AI layers being written: asked again (never refreshed) until they are in
        if ((m or {}).get("ai") or {}).get("state") != "working":
            break
        print("  the map is being written: waiting", flush=True)
        time.sleep(60)
        m = get(base, "/research/sector", {"q": name, "region": r})
    if ((m or {}).get("ai") or {}).get("state") == "working":
        print(f"{t['slug']}: the map is still being written; not captured")
        return None
    dive = get(base, "/research/theme-dive", {"q": name, "region": r})
    if not dive:
        return None
    business = get(base, "/research/theme-dive/business", {"q": name, "region": r}) if r == "IN" else None
    companies, named = company_pages(base, t, m, dive, n_companies)
    return {"schema": SCHEMA, "source": "public", "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "region": r,
            "theme": name, "q": t["q"], "slug": t["slug"], "user_made": bool(t.get("user_made")),
            "map": m, "dive": dive, "business": business, "companies": companies, "named": named,
            # what only the admin capture holds (stored page facts as the figures stage reads them, index rows, sector pieces, primer)
            "page_facts": None, "index_rows": None, "metrics": None, "segments": None, "primer": None}


def capture_admin(base: str, t: dict, n_companies: int = 30) -> dict | None:
    name = t["q"]
    if not t.get("user_made"):
        items = (get(base, "/research/theme-library/suggest", {"q": t["q"], "region": t["region"]}) or {}).get("items") or []
        name = items[0]["name"] if items else name
    got = get(base, "/admin/theme-engine/golden-inputs", {"q": name, "region": t["region"]})
    if not got:
        return None
    print(f"{t['slug']}: {got.get('theme') or name} ({t['region']}, admin)", flush=True)
    return with_public_parts(base, t, name, got, n_companies)


def with_public_parts(base: str, t: dict, name: str, got: dict, n_companies: int) -> dict:
    """int163: an admin capture with what only the public capture held: the business-update figures (the admin route's own when it has
    them, else the public route's; none for a US theme), the company pages of the largest and the named members, the review's names."""
    r = t["region"]
    business = got.get("business")
    if business is None and "business" not in got and r == "IN":            # an admin route deployed before int163
        business = get(base, "/research/theme-dive/business", {"q": name, "region": r})
    companies, named = company_pages(base, t, got.get("map"), got.get("dive"), n_companies)
    return {**got, "business": business, "companies": companies, "named": named, "slug": t["slug"], "user_made": bool(t.get("user_made")),
            "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


TRIM = (("dive", "sections"), ("dive", "checks"), ("dive", "changes"), ("dive", "subs"), ("map", "news"), ("dive", "figures_basis"))


def write(t: dict, data: dict) -> pathlib.Path:
    d = GOLDEN / t["slug"]
    d.mkdir(parents=True, exist_ok=True)
    p = d / "inputs.json.gz"
    trimmed = []
    while True:
        raw = gzip.compress(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
        if len(raw) <= LIMIT:
            break
        cut = next(((a, b) for a, b in TRIM if isinstance(data.get(a), dict) and b in data[a]), None)
        if cut is None:
            break
        data[cut[0]].pop(cut[1])
        trimmed.append(".".join(cut))
    if trimmed:
        data["trimmed"] = trimmed
        raw = gzip.compress(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)
    p.write_bytes(raw)
    print(f"  wrote {p.relative_to(ROOT)} {len(raw) // 1024} KB" + (f" (trimmed {', '.join(trimmed)})" if trimmed else ""), flush=True)
    return p


def load(slug: str) -> dict:
    return json.loads(gzip.decompress((GOLDEN / slug / "inputs.json.gz").read_bytes()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--source", choices=("admin", "public"), default="public")
    ap.add_argument("--only", default="")
    ap.add_argument("--companies", type=int, default=30)
    ap.add_argument("--base", default=os.environ.get("STRATLAB_API", BASE))
    ap.add_argument("--skip-existing", action="store_true")
    a = ap.parse_args(argv)
    only = {x for x in a.only.split(",") if x}
    for t in themes():
        if only and t["slug"] not in only:
            continue
        if a.skip_existing and (GOLDEN / t["slug"] / "inputs.json.gz").exists():
            continue
        data = capture_admin(a.base, t, a.companies) if a.source == "admin" else capture_public(a.base, t, a.companies)
        if data:
            write(t, data)


if __name__ == "__main__":
    main()
