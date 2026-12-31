"""What every stored company's deck says it does, as one list, and what changed in it between two builds of the engine: a later change to the rule
(app/what_it_does, app/one_sentence) is read as a short difference, never company by company.

  python -m tools.company_lines build <companies.json> <list.json>     every line, with where it comes from, and the counts
  python -m tools.company_lines changed <old list.json> <new list.json>          only the companies whose line is another, its old line above its new one

companies.json: {"IN:VOLTAS": {"name", "text" (the kept description), "industry" (a path, or "A > B"), "segments" (names, the largest first),
"entry" (its kept encyclopedia entry: {"extract", "url"})}}. It holds
other people's words, so it stays out of the repository; the live server's kept descriptions, or a capture of them, give it."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

SAID = {"own": "its own words", "quote": "its own words, as a quote", "entry": "the encyclopedia's", "fields": "our own fields", "none": "nothing"}


def line_of(region: str, sym: str, o: dict) -> dict:
    """{"from", "line", "also"}: the line of one company, as its deck prints it, and its other sentences that may be printed."""
    from app import what_it_does as W
    from app.one_sentence import QUOTED
    from app.theme_engine.narrative.text import short_name
    from app.theme_engine.universe.text import industry_path
    short = short_name(o.get("name") or sym) or sym
    got = W.own(o.get("text"), region, o.get("name") or sym, sym, short)
    if got:
        return {"from": "quote" if QUOTED.match(got[0]) else "own", "line": got[0], "also": list(got[1:])}
    if e := W.of_entry(o.get("entry"), o.get("name") or sym, sym, short):
        return {"from": "entry", "line": e["text"], "also": []}
    path, parts = industry_path(o.get("industry")), list(o.get("segments") or [])
    t = W.from_fields(short, path, parts, region)
    return {"from": "fields" if t else "none", "line": t, "also": []}


def why_none(o: dict) -> str:
    """Why a company's own words give no line: no words kept, words that are only a list of its filings, or words of which no sentence proves itself."""
    t = str(o.get("text") or "").strip()
    return "no description kept" if not t else "only the titles of its filings" if t.startswith("From its own filings") else "every sentence refused"


def build(companies: dict[str, dict]) -> dict[str, dict]:
    out = {}
    for k, o in sorted(companies.items()):
        region, sym = k.split(":", 1)
        out[k] = line_of(region, sym, o)
        if out[k]["from"] not in ("own", "quote"):
            out[k]["why"] = why_none(o)
    return out


def counts(got: dict[str, dict]) -> list[str]:
    n = Counter((k[:2], x["from"], x.get("why", "")) for k, x in got.items())
    return [f"{c:6,}  {r}  {SAID[f]}{f' ({w})' if w else ''}" for (r, f, w), c in sorted(n.items())] + ["  no line: " + ", ".join(k for k, x in got.items() if not x["line"])]


def changed(old: dict[str, dict], new: dict[str, dict]) -> list[str]:
    out = []
    for k in sorted(set(old) | set(new)):
        a, b = old.get(k) or {}, new.get(k) or {}
        if a.get("line") != b.get("line") or a.get("also", []) != b.get("also", []):
            out.append(f"{k}\n  - {a.get('line') or '(no line)'}\n  + {b.get('line') or '(no line)'}")
            out += [f"    also gone: {x}" for x in a.get("also", []) if x not in b.get("also", []) and x != b.get("line")]
            out += [f"    also new: {x}" for x in b.get("also", []) if x not in a.get("also", []) and x != a.get("line")]
    return out


def main(argv: list[str]) -> int:
    read = lambda p: json.loads(Path(p).read_text())          # noqa: E731
    if len(argv) == 3 and argv[0] == "build":
        got = build(read(argv[1]))
        Path(argv[2]).write_text(json.dumps(got, ensure_ascii=False, indent=0))
        print(f"{len(got):,} companies", *counts(got), sep="\n")
    elif len(argv) == 3 and argv[0] == "changed":
        got = changed(read(argv[1]), read(argv[2]))
        print(*got, f"{sum(not x.startswith('    ') for x in got):,} companies changed", sep="\n")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
