"""The layout gates L1-L9 (plan section 5) over laid-out pages (scenes from paginate.compose, or any scene). Builder C's gates/layout.py
calls `check` and folds the findings into its GateReport.

L1 (P0) nothing is cut off: every primitive inside its page, every text inside its box, no ellipsis, nothing the paginator could not fit.
L2 (P0) nothing below 11 pt.
L3 (P0) numbers never wrap; names take at most 2 lines. R217 (P1): no word is ever drawn in two pieces.
L4 (P1) pages are at least 45% full (the appendix included).
L5 (P0) no label collisions (text over text, and collisions a visual reported); round 4: no label over a dot, no leader line through
        another label and no two leader lines crossing.
L6 (P1) every section page has a headline and leads with a visual (deck241: the page right behind a section's picture may be its figures' table).
L7 (P1) consistent precision: numbers that share a group (a table column, an axis) and a unit form print the same number of decimals.
        The formatter's own rules make different unit forms ("₹4,512 cr" below a lakh crore, "₹2.34 lakh cr" from it; $ m and $ bn), so
        each form is compared within itself (an amount under 10, "₹9.5 cr", is a form of its own); a cell the formatter prints whole on
        purpose is tagged into a group of its own (":whole").
L8 (P1) required sections are present.
L9 (P1) the palette is colour-blind safe (the token palette, and the category colours each visual uses)."""
from __future__ import annotations

import re

from ..contracts import Finding
from . import tokens as tk
from .grid import Box
from .scene import Circle, Poly, Rect, Scene, Text, label_overlaps, mark_overlaps

SEVERITY = {"L1": "P0", "L2": "P0", "L3": "P0", "L4": "P1", "L5": "P0", "L6": "P1", "L7": "P1", "L8": "P1", "L9": "P1"}
_NUM = re.compile(r"[-+−]?\d[\d,]*(?:\.(\d+))?")
TOL = 0.01


def _f(code: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity=SEVERITY[code], subject=subject, message=message)


def unit_form(text: str) -> str:
    """What a printed number says besides its digits ("₹lakhcr", "₹cr", "%", "x"): the unit form its precision is compared within. A
    money amount under 10 is a form of its own ("₹cr<10"): the formatter gives it a decimal ("₹9.5 cr" beside "₹4,512 cr")."""
    t = str(text)
    form = re.sub(r"\s+", "", _NUM.sub("", t, count=1))
    m = _NUM.search(t)
    if m and ("₹" in form or "$" in form):
        try:
            if abs(float(m.group(0).replace(",", "").replace("−", "-"))) < 10:
                form += "<10"
        except ValueError:
            pass
    # rel225: a multiple under a tenth is printed to two decimals (fmt.times: a debt to equity of 0.03x, never "0.0x"), beside larger ones to one
    if m and t[m.end():m.end() + 1] == "x" and 0 < abs(float(m.group(0).replace(",", "").replace("\u2212", "-"))) < 0.1:
        form = form.replace("<", "") + "<0.1"
    return form


def decimals(text: str) -> int | None:
    """Decimals of the first number in `text` (None when it has none)."""
    m = _NUM.search(text)
    return None if not m else len(m.group(1) or "")


def check_scene(sc: Scene, subject: str = "") -> list[Finding]:
    """L1, L2, L3, L5, L7 and L9 on one scene (a page or a single visual)."""
    subject = subject or sc.id or sc.kind
    out: list[Finding] = []
    page = Box(0, 0, sc.w, sc.h)
    groups: dict[str, set] = {}
    cats: set[str] = set()
    for child in sc.scenes():
        for msg in child.overflow:
            out.append(_f("L1", subject, msg))
        for msg in child.cut:                           # R217: "electrici" / "ty"
            out.append(Finding(code="L3", severity="P1", subject=subject, message=f"a word drawn in two pieces: {msg}"))
        for msg in child.collisions:
            out.append(_f("L5", subject, f"{child.id or child.kind}: {msg}"))
        for msg in mark_overlaps(child):                # round 4: a label over a dot, a leader through a label, leaders crossing
            out.append(_f("L5", subject, f"{child.id or child.kind}: {msg}"))
    for it, ox, oy, owner in sc.walk():
        b = it.box()
        b = Box(b.x + ox, b.y + oy, b.w, b.h)
        if not page.contains(b, TOL):
            out.append(_f("L1", subject, f"{it.t} of {owner.id or owner.kind} outside the page at ({b.x:.2f}, {b.y:.2f})"))
        if isinstance(it, Rect | Circle | Poly) and it.role.startswith("cat:"):
            cats.add(it.fill)
        if not isinstance(it, Text):
            continue
        joined = " ".join(it.lines)
        if "…" in joined or "..." in joined:
            out.append(_f("L1", subject, f"ellipsis in '{joined[:60]}'"))
        if any(w > it.w + TOL for w in it.widths):
            out.append(_f("L1", subject, f"'{joined[:60]}' wider than its box"))
        if it.need_h() > it.h + TOL:
            out.append(_f("L1", subject, f"'{joined[:60]}' taller than its box"))
        if it.size < tk.FLOOR - 1e-9:
            out.append(_f("L2", subject, f"'{joined[:40]}' at {it.size} pt"))
        if it.role == "number" and len(it.lines) > 1:
            out.append(_f("L3", subject, f"number '{joined}' wraps"))
        if it.role == "name" and len(it.lines) > 2:
            out.append(_f("L3", subject, f"name '{joined[:60]}' takes {len(it.lines)} lines"))
        if it.group and it.role in ("number", "value", "tick"):
            d = decimals(joined)
            if d is not None:
                form = unit_form(joined)
                groups.setdefault(f"{owner.id}:{it.group}" + (f" [{form}]" if form else ""), set()).add(d)
    for a, b in label_overlaps(sc):
        out.append(_f("L5", subject, f"'{a[:40]}' collides with '{b[:40]}'"))
    for g, ds in groups.items():
        if len(ds) > 1:
            out.append(_f("L7", subject, f"{g} mixes {sorted(ds)} decimals"))
    if len(cats) > 1:
        rep = tk.palette_report(sorted(cats))
        bad = {k: v for k, v in rep["pairs"].items() if v["delta_e"] < tk.T["palette_rules"]["min_delta_e_ok"]}
        if bad:
            out.append(_f("L9", subject, f"category colours too close under {sorted(bad)}"))
    return out


def check(pages: list[Scene], pagination=None, required: list[str] | tuple = ()) -> list[Finding]:
    """Every layout finding over a document's pages."""
    out: list[Finding] = []
    rep = tk.palette_report()
    if not rep["ok"]:
        out.append(_f("L9", "tokens", f"categorical palette fails: {rep}"))
    seen: set[str] = set()
    drawn = ""                                          # the section of the page before, when that page leads with a visual
    for n, sc in enumerate(pages, 1):
        subj = f"page {n}"
        out.extend(check_scene(sc, subj))
        meta = sc.meta
        seen.update(meta.get("sections") or [meta.get("section", "")])
        if meta.get("fill") is not None and meta["fill"] < tk.MIN_FILL:
            out.append(_f("L4", subj, f"{meta['fill']:.0%} full"))
        if meta.get("page_kind") == "section":
            if not str(meta.get("headline") or "").strip():
                out.append(_f("L6", subj, "no headline"))
            behind = meta.get("own_page") and drawn and drawn == meta.get("section")
            if not meta.get("lead_visual") and not behind:
                out.append(_f("L6", subj, "does not lead with a visual"))
        drawn = meta.get("section", "") if meta.get("page_kind") == "section" and meta.get("lead_visual") else ""
    if pagination is not None:
        for p in pagination.problems:
            out.append(_f(p["code"], f"page {p['page'] + 1}", f"{p['block']}: {p['why']}"))
    for r in required:
        if r not in seen:
            out.append(_f("L8", r, "required section missing"))
    # one finding per (code, subject, message)
    uniq, keys = [], set()
    for f in out:
        k = (f.code, f.subject, f.message)
        if k not in keys:
            keys.add(k)
            uniq.append(f)
    return uniq
