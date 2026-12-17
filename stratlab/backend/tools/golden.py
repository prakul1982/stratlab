"""r1c (theme engine rebuild, release 1, builder C): the golden set's harness.

    python -m tools.golden check            the golden set is whole (inputs, truth) and the deterministic checks hold
    python -m tools.golden diff [slug ...]   what the current engine makes of each golden theme against the approved snapshot
    python -m tools.golden approve [slug ...] accept the current output as the new snapshot (tests/golden/<slug>/approved.json)
    python -m tools.golden recall           the reviewer against the v1 review's findings (tests/golden/defects_key.json)
    python -m tools.golden baseline         re-run the reviewer on the v1 PDFs and rewrite tests/golden/BASELINE.md

(`make golden-diff` / `make golden-approve` in stratlab/backend run the second and third.)

cdeck0 (company plan phase 0, section 8): `--kind company` runs check, diff and approve over the company deck's golden set
(tests/golden_company: companies.json's 15 companies, each with inputs.json.gz from tools/company_capture.py, truth.yaml and approved.json):

    python -m tools.golden check --kind company
    python -m tools.golden diff --kind company [slug ...]
    python -m tools.golden approve --kind company [slug ...]

(`make golden-diff KIND=company`.) Until the company engine builds a model (phase 1), a company's snapshot is the inventory of its frozen
inputs (which parts are stored, how many years, quarters, holdings, deals, filings, peers, and the latest year's and quarter's labels and
figures), so a re-capture that loses a part or a year shows in the diff; phase 1 adds the model's figures, flags and grade to it.
The default kind is "theme": every theme command is exactly as before.

The snapshot of a theme is what can be worked out offline from its frozen inputs: its membership (B's compat.membership_from_v1 until
builder A's universe is in, then universe.build_membership), each member's role and layer, the layers' counts and the dive's aggregates,
and its agreement with truth.yaml (M11: role >= 98%, layer >= 95%). `diff` prints membership moves and aggregate deltas; nothing changes
until `approve`. New tests never hand-edit string asserts: they compare against approved.json.

int163: a capture is read in either schema (inputs): the public capture's or the admin route's. Admin captures taken before the admin capture
carried the public parts (business-update figures, company pages, the review's names) have them from tests/golden/<slug>/
interim_public_parts.json.gz, taken from the theme's earlier public capture, until the theme is re-captured (then the file is removed)."""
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
    # r1m: always this subset reader, as CI reads it (CI has no PyYAML): YAML 1.1 reads a bare `symbol: ON` (ON Semiconductor) as true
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


PUBLIC_PARTS = ("business", "companies", "named")         # what the public capture held and an admin capture before int163 did not
INTERIM = "interim_public_parts.json.gz"


def interim_parts(slug: str) -> dict | None:
    """int163 (interim, until each theme is re-captured with tools/golden_capture.py --source admin, which now carries them): for a theme
    whose capture is an admin capture taken before the admin capture held the public parts, those parts (business, companies, named) taken
    unchanged from the theme's earlier public capture (git show d64125f5:stratlab/backend/tests/golden/<slug>/inputs.json.gz), kept in
    tests/golden/<slug>/interim_public_parts.json.gz. Remove the file once the theme is re-captured (test_golden fails while both are there)."""
    p = GOLDEN / slug / INTERIM
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else None


def inputs(slug: str) -> dict | None:
    """A golden theme's capture, either schema: a public capture (map, dive, business, companies, named) or an admin capture (the stored
    inputs: page facts, quarters, metrics, segments, facts, figures, evidence, placement, ...; with int163's route also business, companies
    and named). An admin capture without the public parts has them from the theme's interim file (interim_parts), and says so in
    `interim` ({parts, from_commit, captured_at}): those parts are as old as that earlier public capture."""
    p = GOLDEN / slug / "inputs.json.gz"
    if not p.exists():
        return None
    data = json.loads(gzip.decompress(p.read_bytes()))
    missing = [k for k in PUBLIC_PARTS if k not in data]
    extra = interim_parts(slug) if missing else None
    if extra:
        data.update({k: extra.get(k) for k in missing})
        data["interim"] = {"parts": missing, "from_commit": extra.get("from_commit"), "captured_at": extra.get("captured_at")}
    return data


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


def baseline_md(results: list[dict], rec: dict, bare: dict | None = None) -> str:
    lines = ["# Golden set: v1 baseline grades",
             "",
             "r1c (release 1, builder C). The deterministic pass of `tools/review_deck.py` run on the latest live v1 PDFs already downloaded",
             "(scratchpad rand3/ of 11 Dec 2026, rand2/, rand5/, ac/; not committed), with each golden theme's truth.yaml where there is one.",
             "Grade (plan section 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, D below; any P0 is an F.",
             "Regenerate: `python -m tools.golden baseline --pdfs <folder holding rand3/ rand2/ rand5/ ac/>`.",
             "",
             f"Reviewer recall against the v1 review (rand3/review/defects.md, {rec['of']} instances in tests/golden/defects_key.json): "
             f"**{rec['found']} of {rec['of']} ({rec['recall']:.0%})**"
             + (f"; without the truth files (generic checks only: no M11, no truth-aware F5) {bare['found']} of {bare['of']} "
                f"({bare['recall']:.0%})." if bare else "."),
             "The truth files were written from the same review (the named companies), so the M11 part of the recall shows the check works,",
             "not that it finds misplacements nobody named; the generic checks' number is the fair measure for themes without truth.",
             "Precision is not measured against a key (the review lists defects, not clean pages); sampled findings outside the key are",
             "mostly real (more of the same root causes on other pages and files), with known noise in L7 precision on chart labels.",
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


# ---------- the engine on the frozen inputs: snapshot, diff, approve ----------

class GoldenSource:
    """The readers the engine's membership stage takes (theme_routes.sources' shape), answered from a capture only: no store, no network."""

    def __init__(self, data: dict):
        self.data = data
        # harness184: a company's words are read exactly as production's src.about reads them (theme_routes.kept_about): its whole stored
        # description, through the same reading (theme_routes.stored_words: the lines of its own filings are not its description), never
        # the map's line before it. The map's line (cut at about 200 characters) was read first here until harness184, so an offline build
        # could place a company by words the live one never read, and miss what its whole description says. With no stored description
        # the universe itself falls back to the map's line (universe.build_membership, about_from "map_line"), as it does live.
        stored = {s: e for s, e in (data.get("evidence") or {}).items()}          # an admin capture: the stored descriptions as read live
        stand_in: dict = {}
        # int163: the company pages' words stand in for stored descriptions only in a public capture (no `evidence`): an admin capture
        # holds the stored descriptions the live placement reads, and its company pages (or its interim ones) never go before them
        for s, c in ((data.get("companies") or {}) if not data.get("evidence") else {}).items():
            a = c.get("about") if isinstance(c, dict) else None
            if isinstance(a, dict):          # r1m: the public page's {profile, wiki}: its text, never the dict written out as JSON
                a = next((str(a[k]) for k in ("profile", "wiki") if isinstance(a.get(k), str) and a[k].strip()), None)
            if isinstance(a, str) and a.strip():
                stand_in.setdefault(s, a)
        # r1m: the captured dive's rows: the line of each member's own stored words v1 read (its last resort as a description here) and
        # the figures v1 read from its stored page (a public capture keeps no page facts: these stand in for them, as the live app reads them)
        self._rows = {r["symbol"]: r for b in (data.get("dive") or {}).get("layers") or [] for r in b.get("companies") or []
                      if isinstance(r, dict) and r.get("symbol")}
        for s, r in self._rows.items():
            if isinstance(r.get("what"), str) and r["what"].strip():
                stand_in.setdefault(s, r["what"])

        def read(sym):
            # what is stored for the company, as theme_routes._about_reader answers: the capture's stored record when it holds one (even an
            # empty one: then it has none, as live), else the capture's stand-in for a record it did not take (a company page, the dive's row)
            if sym in stored:
                return stored[sym] if isinstance(stored[sym], str) else None
            return stand_in.get(sym)
        from app.intel.theme_routes import stored_words
        self.about = stored_words(read)
        # every description this source answers, as it answers it (int163's check that none is a page's dict written out)
        self._about = {s: a for s in sorted(set(stored) | set(stand_in)) if (a := self.about(s))}

    def __getattr__(self, name):
        # design round 2: a capture that holds the members' stored document reads (the admin route's "documents", from the release that
        # added it) answers the engine's documents reader with them, so the family's own measures (beds, occupancy, ARPOB, capacity...)
        # are read as production reads them; an older capture has no such reader and the build is as before
        if name == "documents" and isinstance(self.__dict__.get("data", {}).get("documents"), dict):
            docs = self.__dict__["data"]["documents"]
            return lambda sym: docs.get(sym)
        # vet: the business-update rows the capture holds (theme_routes.business_of on the checked map: each row is business_reader()'s
        # answer for its company, with its symbol) answer the engine's business reader, as production's figures/readers.attach does, so
        # a bank's CASA ratio read from its business update reaches the golden build as it reaches the live one
        if name == "business" and isinstance(self.__dict__.get("data", {}).get("business"), dict):
            biz = self.__dict__["data"]["business"]
            rows = {str(r["symbol"]): r for grp in (biz.get("layers") or []) + (biz.get("subs") or []) for r in grp.get("rows") or []
                    if isinstance(r, dict) and r.get("symbol")}
            if rows:
                return lambda sym: rows.get(sym)
        raise AttributeError(name)

    def segments(self, sym):
        return (self.data.get("segments") or {}).get(sym)

    def annual_form(self, sym):
        """r1m: the form of the company's stored annual report (a US filer's 10-K, 20-F or 40-F), as its stored page's source record says
        it; a public capture keeps no page facts, so it is read from that record in the captured dive's row ("" when none)."""
        r = self._rows.get(sym) or {}
        m = re.match(r"\s*(10-K|20-F|40-F)\b", str((r.get("source") or {}).get("document") or ""))
        return m.group(1) if m else ""

    def facts(self, sym):
        """r1m: the stored page's facts the membership stage reads (name, official industry, market value, latest revenue, report form):
        the capture's page facts when it has them (an admin capture), else what the captured dive's row read from that page; None for a
        company the dive did not read (as a company with no stored page)."""
        pf = (self.data.get("page_facts") or {}).get(sym)
        if isinstance(pf, dict) and pf:
            return pf
        r = self._rows.get(sym)
        if not r:
            return None
        return {"name": r.get("name"), "industry": r.get("industry") or r.get("official_industry"), "market_cap": r.get("cap"),
                "revenue": r.get("revenue"), "price_at": r.get("price_at"), "annual_form": self.annual_form(sym)}


def membership_of(data: dict):
    """The engine's membership for a capture: builder A's universe when it is there, else compat.membership_from_v1 (pipeline.membership_for)."""
    from app.theme_engine import pipeline
    m = data.get("map") or {}
    return pipeline.membership_for(data["region"], data["theme"], m, data.get("dive"), GoldenSource(data))


def agreement(mem, t: dict | None) -> dict:
    """M11: agreement with truth on role (>= 98%) and layer (>= 95%), over the truth entries the membership decides."""
    if not t:
        return {"role": None, "layer": None, "n": 0, "disagree": []}
    names = {d.layer_id: x.name for x in mem.layers for d in mem.decisions if d.layer_id == x.id}
    by = {d.symbol: d for d in mem.decisions}
    role_ok = layer_ok = n = nl = 0
    dis = []
    for c in t.get("companies") or []:
        s = c.get("symbol")
        if not s or c.get("role") == "unconfirmed":
            continue
        d = by.get(s)
        got_role = d.role if d else "excluded"
        n += 1
        want = c.get("role")
        ok_r = got_role == want or (want in ("supplier", "customer", "excluded") and got_role in ("supplier", "customer", "excluded"))
        role_ok += ok_r
        if want in ("core", "adjacent", "conglomerate_segment"):
            nl += 1
            from tools.review_deck import _accepts
            lay = names.get(d.layer_id) if d else None
            ok_l = bool(lay) and _accepts(c, lay)
            layer_ok += ok_l
        else:
            ok_l = True
        if not (ok_r and ok_l):
            dis.append({"symbol": s, "name": c.get("name"), "want": [want, c.get("layer")], "got": [got_role, names.get(d.layer_id) if d else None]})
    return {"role": round(role_ok / n, 3) if n else None, "layer": round(layer_ok / nl, 3) if nl else None, "n": n, "disagree": dis}


def snapshot(slug: str) -> dict | None:
    data = inputs(slug)
    if not data:
        return None
    mem, _ = membership_of(data)
    layer_name = {x.id: x.name for x in mem.layers}
    dive = data.get("dive") or {}
    agg = {}
    for r in (dive.get("chain") or {}).get("rows") or []:
        agg[str(r.get("layer"))] = {k: r.get(k) for k in ("n", "listed", "revenue", "ebitda", "net", "roce") if k in r}
    return {"slug": slug, "theme": data.get("theme"), "captured_at": data.get("captured_at"), "source": data.get("source"),
            "membership_by": sorted({d.decided_by for d in mem.decisions}),
            "layers": [{"id": x.id, "name": x.name, "role": x.role, "members": sum(1 for d in mem.decisions if d.layer_id == x.id and d.counted())}
                       for x in mem.layers],
            "decisions": {d.symbol: [d.role, layer_name.get(d.layer_id or "", d.layer_id), d.confidence] for d in sorted(mem.decisions, key=lambda d: d.symbol)},
            "aggregates": agg,
            "truth": {k: v for k, v in agreement(mem, truth(slug)).items() if k != "disagree"}}


def diff(old: dict | None, new: dict) -> list[str]:
    if not old:
        return [f"{new['slug']}: no approved snapshot yet ({len(new['decisions'])} decisions, {len(new['layers'])} layers)"]
    out = []
    o, n = old.get("decisions") or {}, new.get("decisions") or {}
    for s in sorted(set(o) | set(n)):
        if o.get(s) != n.get(s):
            out.append(f"  {s}: {o.get(s)} -> {n.get(s)}")
    for lay in sorted(set(old.get("aggregates") or {}) | set(new.get("aggregates") or {})):
        a, b = (old.get("aggregates") or {}).get(lay) or {}, (new.get("aggregates") or {}).get(lay) or {}
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                out.append(f"  {lay} {k}: {a.get(k)} -> {b.get(k)}")
    if old.get("truth") != new.get("truth"):
        out.append(f"  truth agreement: {old.get('truth')} -> {new.get('truth')}")
    return ([f"{new['slug']}: {len(out)} change(s)"] + out) if out else [f"{new['slug']}: no change"]


def approved(slug: str) -> dict | None:
    p = GOLDEN / slug / "approved.json"
    return json.loads(p.read_text()) if p.exists() else None


def approve(slug: str) -> None:
    s = snapshot(slug)
    if s:
        (GOLDEN / slug / "approved.json").write_text(json.dumps(s, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def check() -> list[str]:
    """What the CI test asserts, as problems (empty: the golden set is whole)."""
    probs = []
    for t in themes():
        d = GOLDEN / t["slug"]
        p = d / "inputs.json.gz"
        if not p.exists():
            probs.append(f"{t['slug']}: no inputs.json.gz")
            continue
        if p.stat().st_size > 1_500_000:
            probs.append(f"{t['slug']}: inputs.json.gz is {p.stat().st_size} bytes (limit 1.5 MB)")
        data = inputs(t["slug"])
        if data.get("schema") != "golden-inputs/1" or not data.get("dive"):
            probs.append(f"{t['slug']}: not a golden-inputs/1 capture with a dive")
        raw = {k for k in PUBLIC_PARTS if k not in (data.get("interim") or {}).get("parts", [])}
        if (d / INTERIM).exists() and raw == set(PUBLIC_PARTS):
            probs.append(f"{t['slug']}: re-captured with the public parts: remove {INTERIM} (int163's interim file)")
        if [k for k in PUBLIC_PARTS if k not in data]:
            probs.append(f"{t['slug']}: no {', '.join(k for k in PUBLIC_PARTS if k not in data)} (re-capture, or the interim file)")
        tr = truth(t["slug"])
        if not tr:
            probs.append(f"{t['slug']}: no truth.yaml")
            continue
        for c in tr.get("companies") or []:
            if c.get("role") not in ROLES:
                probs.append(f"{t['slug']}: {c.get('name')}: role {c.get('role')!r} not one of {ROLES}")
            if c.get("role") in ("core", "adjacent", "conglomerate_segment") and not c.get("layer"):
                probs.append(f"{t['slug']}: {c.get('name')}: a {c.get('role')} member with no layer")
    return probs


# ---------- cdeck0: the company deck's golden set (tests/golden_company) ----------
GOLDEN_COMPANY = ROOT / "tests" / "golden_company"
COMPANY_SCHEMA = "company-inputs/1"
COMPANY_COUNT = 15
COMPANY_LIMIT = 1_500_000
COMPANY_TRUTH_KEYS = ("symbol", "family", "basis")      # what a company's truth.yaml says at least, once it is written


def companies(root: pathlib.Path | None = None) -> list[dict]:
    return json.loads(((root or GOLDEN_COMPANY) / "companies.json").read_text())["companies"]


def company_inputs(slug: str, root: pathlib.Path | None = None) -> dict | None:
    p = (root or GOLDEN_COMPANY) / slug / "inputs.json.gz"
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else None


def company_truth(slug: str, root: pathlib.Path | None = None) -> dict | None:
    p = (root or GOLDEN_COMPANY) / slug / "truth.yaml"
    return load_truth(p) if p.exists() else None


def _n(x) -> int:
    return len(x) if isinstance(x, (list, dict)) else 0


def _cols(table) -> list[str]:
    return [str(c) for c in ((table or {}).get("cols") or [])] if isinstance(table, dict) else []


def company_snapshot(slug: str, root: pathlib.Path | None = None) -> dict | None:
    """What can be worked out offline from a company's frozen inputs before the company engine builds a model (see the module's note)."""
    d = company_inputs(slug, root)
    if not d:
        return None
    facts = d.get("page_facts") if isinstance(d.get("page_facts"), dict) else {}
    page = ((d.get("long") or {}).get("page")) if isinstance(d.get("long"), dict) else None
    page = page if isinstance(page, dict) else {}
    years = [y for y in facts.get("years") or [] if isinstance(y, dict)]
    quarters = [q for q in (d.get("quarters") if isinstance(d.get("quarters"), list) else []) if isinstance(q, dict)]
    pl = _cols(page.get("pl"))
    hold = _cols(page.get("shareholding"))
    fil = d.get("filings") if isinstance(d.get("filings"), dict) else {}
    parts = ("page_facts", "long", "long_piece", "shareholding", "deals", "report_card", "business", "segments", "kpi_collect",
             "sector_metrics", "filings", "prices", "peers", "themes")
    return {"slug": slug, "symbol": d.get("symbol"), "region": d.get("region"), "schema": d.get("schema"), "captured_at": d.get("captured_at"),
            "parts": {k: d.get(k) not in (None, {}, []) for k in parts},
            "counts": {"page_years": len(years), "page_quarters": len(quarters), "long_years": len([c for c in pl if c.upper() != "TTM"]),
                       "long_quarters": len(_cols(page.get("quarters"))), "holding_quarters": len(hold),
                       "named_quarters": _n(((d.get("shareholding") or {}).get("named") or {}).get("q")),
                       "deals": _n((d.get("deals") or {}).get("items")), "red_flags": _n(fil.get("red_flags")),
                       "documents": _n(fil.get("documents")), "segments": _n(d.get("segments")),
                       "peers": _n((d.get("peers") or {}).get("members")), "themes": _n(d.get("themes")),
                       "bars": _n((d.get("prices") or {}).get("bars"))},
            "latest": {"year": (years[-1].get("year") if years else None), "sales": (years[-1].get("sales") if years else None),
                       "profit": (years[-1].get("profit") if years else None), "quarter": (quarters[-1].get("quarter") if quarters else None),
                       "long_year": next((c for c in reversed(pl) if c.upper() != "TTM"), None), "basis": page.get("basis")},
            "trimmed": [x for x in d.get("trimmed") or [] if isinstance(x, str)]}


def _flat(x, path: str = "") -> dict:
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            out.update(_flat(v, f"{path}.{k}" if path else str(k)))
        return out
    return {path: x}


def company_diff(old: dict | None, new: dict) -> list[str]:
    if not old:
        return [f"{new['slug']}: no approved snapshot yet ({sum(new['parts'].values())} of {len(new['parts'])} parts stored)"]
    o, n = _flat({k: v for k, v in old.items() if k != "captured_at"}), _flat({k: v for k, v in new.items() if k != "captured_at"})
    out = [f"  {k}: {o.get(k)} -> {n.get(k)}" for k in sorted(set(o) | set(n)) if o.get(k) != n.get(k)]
    return ([f"{new['slug']}: {len(out)} change(s)"] + out) if out else [f"{new['slug']}: no change"]


def company_approved(slug: str, root: pathlib.Path | None = None) -> dict | None:
    p = (root or GOLDEN_COMPANY) / slug / "approved.json"
    return json.loads(p.read_text()) if p.exists() else None


def company_approve(slug: str, root: pathlib.Path | None = None) -> None:
    s = company_snapshot(slug, root)
    if s:
        ((root or GOLDEN_COMPANY) / slug / "approved.json").write_text(json.dumps(s, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def company_check(root: pathlib.Path | None = None) -> list[str]:
    """The company golden set's problems (empty: it is whole): 15 companies, each captured (<= 1.5 MB, company-inputs/1 of its symbol),
    with a truth.yaml that names its symbol, family and basis once written."""
    probs = []
    cs = companies(root)
    slugs = [c.get("slug") for c in cs]
    if len(cs) != COMPANY_COUNT or len(set(slugs)) != COMPANY_COUNT:
        probs.append(f"companies.json lists {len(cs)} companies ({len(set(slugs))} slugs), not {COMPANY_COUNT}")
    for c in cs:
        if not c.get("slug") or not c.get("symbol") or c.get("region") not in ("IN", "US") or not c.get("family"):
            probs.append(f"{c.get('slug')}: a company needs a slug, a symbol, a region (IN or US) and a family")
            continue
        p = (root or GOLDEN_COMPANY) / c["slug"] / "inputs.json.gz"
        if not p.exists():
            probs.append(f"{c['slug']}: no inputs.json.gz (python -m tools.company_capture --only {c['slug']})")
            continue
        if p.stat().st_size > COMPANY_LIMIT:
            probs.append(f"{c['slug']}: inputs.json.gz is {p.stat().st_size} bytes (limit 1.5 MB)")
        d = company_inputs(c["slug"], root) or {}
        if d.get("schema") != COMPANY_SCHEMA or d.get("symbol") != c["symbol"] or d.get("region") != c["region"]:
            probs.append(f"{c['slug']}: not a {COMPANY_SCHEMA} capture of {c['region']}:{c['symbol']}")
        tr = company_truth(c["slug"], root)
        if tr is not None:
            missing = [k for k in COMPANY_TRUTH_KEYS if tr.get(k) in (None, "")]
            if missing:
                probs.append(f"{c['slug']}: truth.yaml has no {', '.join(missing)}")
            elif tr.get("symbol") != c["symbol"]:
                probs.append(f"{c['slug']}: truth.yaml is of {tr.get('symbol')}, not {c['symbol']}")
    return probs


def main_company(cmd: str, slugs: list[str]) -> None:
    slugs = slugs or [c["slug"] for c in companies() if (GOLDEN_COMPANY / c["slug"] / "inputs.json.gz").exists()]
    if cmd == "check":
        probs = company_check()
        print("\n".join(probs) or "the company golden set is whole")
        sys.exit(1 if probs else 0)
    if cmd == "diff":
        if not slugs:
            print("no company is captured yet: python -m tools.company_capture")
        for s in slugs:
            snap = company_snapshot(s)
            if snap:
                print("\n".join(company_diff(company_approved(s), snap)))
    elif cmd == "approve":
        for s in slugs:
            company_approve(s)
            print(f"{s}: approved")
    else:
        sys.exit(f"{cmd} is the theme set's only")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="The golden set: check, diff, approve, recall, baseline.")
    ap.add_argument("cmd", choices=("check", "diff", "approve", "recall", "baseline"))
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--pdfs", default=None, help="the folder holding rand3/ rand2/ rand5/ ac/ (recall, baseline)")
    ap.add_argument("--kind", choices=("theme", "company"), default="theme", help="the theme golden set (default) or the company deck's")
    a = ap.parse_args(argv)
    if a.kind == "company":
        return main_company(a.cmd, a.slugs)
    slugs = a.slugs or [t["slug"] for t in themes() if (GOLDEN / t["slug"] / "inputs.json.gz").exists()]
    if a.cmd == "check":
        probs = check()
        print("\n".join(probs) or "the golden set is whole")
        sys.exit(1 if probs else 0)
    if a.cmd == "diff":
        for s in slugs:
            snap = snapshot(s)
            if snap:
                print("\n".join(diff(approved(s), snap)))
    elif a.cmd == "approve":
        for s in slugs:
            approve(s)
            print(f"{s}: approved")
    else:
        if not a.pdfs:
            sys.exit("--pdfs <folder> is needed: the v1 PDFs are not committed")
        res = review_all(a.pdfs)
        rec = recall(res)
        print(f"recall {rec['found']} of {rec['of']} ({rec['recall']:.0%})")
        if a.cmd == "baseline":
            bare = recall(review_all(a.pdfs, with_truth=False))
            (GOLDEN / "BASELINE.md").write_text(baseline_md(res, rec, bare))
            print("wrote tests/golden/BASELINE.md")


if __name__ == "__main__":
    main()
