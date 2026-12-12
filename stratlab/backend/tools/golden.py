"""r1c (theme engine rebuild, release 1, builder C): the golden set's harness.

    python -m tools.golden check            the golden set is whole (inputs, truth) and the deterministic checks hold
    python -m tools.golden diff [slug ...]   what the current engine makes of each golden theme against the approved snapshot
    python -m tools.golden approve [slug ...] accept the current output as the new snapshot (tests/golden/<slug>/approved.json)
    python -m tools.golden recall           the reviewer against the v1 review's findings (tests/golden/defects_key.json)
    python -m tools.golden baseline         re-run the reviewer on the v1 PDFs and rewrite tests/golden/BASELINE.md

(`make golden-diff` / `make golden-approve` in stratlab/backend run the second and third.)

The snapshot of a theme is what can be worked out offline from its frozen inputs: its membership (B's compat.membership_from_v1 until
builder A's universe is in, then universe.build_membership), each member's role and layer, the layers' counts and the dive's aggregates,
and its agreement with truth.yaml (M11: role >= 98%, layer >= 95%). `diff` prints membership moves and aggregate deltas; nothing changes
until `approve`. New tests never hand-edit string asserts: they compare against approved.json."""
from __future__ import annotations

import gzip
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "tests" / "golden"
ROLES = ("core", "adjacent", "supplier", "customer", "conglomerate_segment", "excluded", "unconfirmed")


# ---------- truth.yaml (a small YAML subset, read without PyYAML, which CI doesn't install) ----------

def _scalar(v: str):
    v = v.strip()
    if v.startswith('"'):
        return json.loads(v)
    if v.startswith("["):
        return json.loads(v)
    if v in ("null", "~", ""):
        return None
    if v in ("true", "false"):
        return v == "true"
    if re.fullmatch(r"-?\d+(\.\d+)?", v):
        return float(v) if "." in v else int(v)
    return v


def load_truth(path) -> dict:
    """truth.yaml: top-level `key: value` lines and one list `companies:` of `- key: value` items (continued by indented `key: value`).
    Strings with a colon, a quote or a leading special character are written as JSON strings; lists as JSON lists."""
    text = pathlib.Path(path).read_text()
    try:
        import yaml
        return yaml.safe_load(text)
    except ImportError:
        pass
    out: dict = {}
    cur_list = None
    item = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith((" ", "-")):
            k, _, v = raw.partition(":")
            if v.strip() == "":
                cur_list = out.setdefault(k.strip(), [])
            else:
                out[k.strip()] = _scalar(v)
                cur_list = None
            continue
        s = raw.strip()
        if s.startswith("- "):
            item = {}
            cur_list.append(item)
            s = s[2:]
        k, _, v = s.partition(":")
        item[k.strip()] = _scalar(v)
    return out


def _q(v) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return json.dumps(v, ensure_ascii=False)
    s = str(v)
    if re.fullmatch(r"[A-Za-z][\w .&()/'+,-]*", s) and s not in ("null", "true", "false") and not re.search(r": | #", s):
        return s
    return json.dumps(s, ensure_ascii=False)


def dump_truth(t: dict) -> str:
    lines = [f"# {line}" for line in (t.get("_comment") or "").splitlines()]
    for k, v in t.items():
        if k in ("companies", "_comment"):
            continue
        lines.append(f"{k}: {_q(v)}")
    lines.append("companies:")
    for c in t.get("companies") or []:
        first = True
        for k, v in c.items():
            lines.append(("- " if first else "  ") + f"{k}: {_q(v)}")
            first = False
    return "\n".join(lines) + "\n"


# ---------- inputs ----------

def themes() -> list[dict]:
    return json.loads((GOLDEN / "themes.json").read_text())["themes"]


def inputs(slug: str) -> dict | None:
    p = GOLDEN / slug / "inputs.json.gz"
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else None


def truth(slug: str) -> dict | None:
    p = GOLDEN / slug / "truth.yaml"
    return load_truth(p) if p.exists() else None


# ---------- the reviewer on the v1 PDFs: recall against the review, and the baseline grades ----------

def pdf_pairs(root) -> list[tuple[dict | None, pathlib.Path, pathlib.Path | None]]:
    """(golden theme or None, deck, guide) for every reviewed v1 PDF under `root` (the folder holding rand3/, rand2/, rand5/, ac/)."""
    root = pathlib.Path(root)
    by_deck = {t.get("deck"): t for t in themes() if t.get("deck")}
    out = []
    for d in ("rand3", "rand2", "rand5", "ac"):
        for deck in sorted((root / d).glob("*deck.pdf")):
            stem = deck.name[:-len("deck.pdf")]
            guide = deck.with_name(stem + "guide.pdf")
            out.append((by_deck.get(f"{d}/{stem.rstrip('_')}") or by_deck.get(f"{d}/{stem}"), deck, guide if guide.exists() else None))
    return out


def review_all(root, with_truth: bool = True) -> list[dict]:
    from tools import review_deck
    out = []
    for t, deck, guide in pdf_pairs(root):
        tr = truth(t["slug"]) if (t and with_truth) else None
        res = review_deck.review(deck, guide, tr)
        out.append({"theme": t, "folder": deck.parent.name, "deck": deck, "guide": guide, "result": res})
    return out


def key() -> list[dict]:
    return json.loads((GOLDEN / "defects_key.json").read_text())["items"]


def recall(results: list[dict]) -> dict:
    """Which of the review's instances the reviewer reproduces (same file, a listed page, an accepted code, the named company)."""
    found = [f for r in results if r["folder"] == "rand3" for f in r["result"]["findings"]]
    hit, miss = [], []
    for it in key():
        ok = False
        for file, pages in it["where"]:
            for f in found:
                if f["file"] != file or (pages != [0] and f["page"] not in pages) or (pages == [0] and f["page"] != 0):
                    continue
                if it["codes"] and not any(f["code"].startswith(c) for c in it["codes"]):
                    continue
                if it.get("mention") and it["mention"].lower() not in f["message"].lower():
                    continue
                ok = True
        (hit if ok else miss).append(it)
    n = len(hit) + len(miss)
    by_rc: dict = {}
    for it in hit + miss:
        a = by_rc.setdefault(it["rc"], [0, 0])
        a[1] += 1
        a[0] += it in hit
    return {"found": len(hit), "of": n, "recall": round(len(hit) / n, 3) if n else 0.0, "by_rc": by_rc, "missed": miss}


def baseline_md(results: list[dict], rec: dict) -> str:
    lines = ["# Golden set: v1 baseline grades",
             "",
             "r1c (release 1, builder C). The deterministic pass of `tools/review_deck.py` run on the latest live v1 PDFs already downloaded",
             "(scratchpad rand3/ of 11 Dec 2026, rand2/, rand5/, ac/; not committed), with each golden theme's truth.yaml where there is one.",
             "Grade (plan section 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, D below; any P0 is an F.",
             "Regenerate: `python -m tools.golden baseline --pdfs <folder holding rand3/ rand2/ rand5/ ac/>`.",
             "",
             f"Reviewer recall against the v1 review (rand3/review/defects.md, {rec['of']} instances in tests/golden/defects_key.json): "
             f"**{rec['found']} of {rec['of']} ({rec['recall']:.0%})**.",
             "",
             "| Root cause | Reproduced |", "|---|---|"]
    for rc in sorted(rec["by_rc"], key=lambda x: int(x[2:])):
        a, b = rec["by_rc"][rc]
        lines.append(f"| {rc} | {a} of {b} |")
    lines += ["", "Not reproduced:", ""]
    for it in rec["missed"]:
        where = ", ".join(f + " p" + ",".join(map(str, p)) for f, p in it["where"])
        lines.append(f"- {it['id']} {where}: {it['what']}")
    lines += ["", "## Grades by file", "", "| Folder | File | Golden theme | Pages | Grade | Score | P0 | P1 | Codes (count) |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        res = r["result"]
        for name, g in res["files"].items():
            codes: dict = {}
            for f in res["findings"]:
                if f["file"] == name:
                    c = f["code"].split(" ")[0]
                    codes[c] = codes.get(c, 0) + 1
            cs = ", ".join(f"{c} {n}" for c, n in sorted(codes.items()))
            lines.append(f"| {r['folder']} | {name} | {(r['theme'] or {}).get('slug', '')} | {g['pages']} | {g['grade']} | {g['score']} | {g['P0']} | {g['P1']} | {cs} |")
    return "\n".join(lines) + "\n"
