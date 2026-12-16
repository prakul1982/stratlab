"""cdeck0 (company plan phase 0, section 8): freeze every stored input of a golden company into tests/golden_company/<slug>/inputs.json.gz.

    python -m tools.company_capture [--only slug,slug] [--base URL] [--skip-existing] [--dry-run]

It asks the owner's read-only route, GET /admin/company-engine/inputs/{region}/{symbol} (app/company_engine/inputs.py), once per company
of tests/golden_company/companies.json: the stored page facts, the long history, quarters, shareholding, deals, report card, filings index,
segments, sector metrics, collected sector figures and the peers' identities, as stored (the route reads no source). A company marked
`frozen_history` is captured once and never again (its inputs are the recall test's).

Politeness (production rules, as tools/golden_capture.py, whose `get` it uses): GET only, one request at a time, at least GAP seconds apart,
a 202 or a 429/5xx waited for and asked again, never refresh. The token comes from $STRATLAB_TOKEN or the command in $STRATLAB_TOKEN_CMD,
read afresh for each request. A capture larger than LIMIT bytes gzipped is trimmed of its largest optional parts (TRIM, in order) until it
fits, each part named in `trimmed`; the long history is the last to go."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import pathlib
import time

from tools import golden_capture as GC

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOLDEN_COMPANY = ROOT / "tests" / "golden_company"
LIMIT = 1_500_000
SCHEMA = "company-inputs/1"
ROUTE = "/admin/company-engine/inputs/{region}/{symbol}"
TRIM = (("prices", "bars"), ("filings", "documents"), ("deals", "items"), ("filings", "red_flags"), ("business", "read"), ("long", "page"))


def companies() -> list[dict]:
    return json.loads((GOLDEN_COMPANY / "companies.json").read_text())["companies"]


def capture(base: str, c: dict, get=None) -> dict | None:
    """One company's capture through the admin route, or None when the route did not answer with a company-inputs/1 capture of it."""
    get = get or GC.get
    got = get(base, ROUTE.format(region=c["region"], symbol=c["symbol"]), {})
    if not isinstance(got, dict) or got.get("schema") != SCHEMA or got.get("symbol") != c["symbol"]:
        print(f"{c['slug']}: no capture ({(got or {}).get('schema') if isinstance(got, dict) else got!r})", flush=True)
        return None
    print(f"{c['slug']}: {c['symbol']} ({c['region']})", flush=True)
    return {**got, "slug": c["slug"], "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def packed(data: dict) -> bytes:
    """The capture's file: canonical JSON (sorted keys), gzipped at level 9 with no time in its header (the same capture, the same bytes)."""
    return gzip.compress(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0)


def trim(data: dict, limit: int = LIMIT) -> tuple[dict, bytes]:
    """(the capture, its file) with TRIM's parts dropped in order until the file is at most `limit` bytes; what went is named in
    `trimmed` (after the route's own cuts)."""
    raw = packed(data)
    cut = []
    for a, b in TRIM:
        if len(raw) <= limit:
            break
        if isinstance(data.get(a), dict) and data[a].get(b) is not None:
            data[a][b] = None
            cut.append(f"{a}.{b}")
            raw = packed(data)
    if cut:
        data["trimmed"] = list(data.get("trimmed") or []) + cut
        raw = packed(data)
    return data, raw


def write(c: dict, data: dict, root: pathlib.Path | None = None) -> pathlib.Path:
    d = (root or GOLDEN_COMPANY) / c["slug"]
    d.mkdir(parents=True, exist_ok=True)
    p = d / "inputs.json.gz"
    data, raw = trim(data)
    p.write_bytes(raw)
    cut = [x for x in data.get("trimmed") or [] if "->" not in x]
    print(f"  wrote {p.name} for {c['slug']}: {len(raw) // 1024} KB" + (f" (trimmed {', '.join(cut)})" if cut else ""), flush=True)
    return p


def load(slug: str, root: pathlib.Path | None = None) -> dict:
    return json.loads(gzip.decompress(((root or GOLDEN_COMPANY) / slug / "inputs.json.gz").read_bytes()))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", default="")
    ap.add_argument("--base", default=os.environ.get("STRATLAB_API", GC.BASE))
    ap.add_argument("--skip-existing", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="say what would be asked, ask nothing")
    a = ap.parse_args(argv)
    only = {x for x in a.only.split(",") if x}
    for c in companies():
        if only and c["slug"] not in only:
            continue
        have = (GOLDEN_COMPANY / c["slug"] / "inputs.json.gz").exists()
        if have and (a.skip_existing or c.get("frozen_history")):
            print(f"{c['slug']}: kept" + (" (frozen history)" if c.get("frozen_history") else ""), flush=True)
            continue
        if a.dry_run:
            print(f"{c['slug']}: GET {a.base}{ROUTE.format(region=c['region'], symbol=c['symbol'])}", flush=True)
            continue
        data = capture(a.base, c)
        if data:
            write(c, data)


if __name__ == "__main__":
    main()
