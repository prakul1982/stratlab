"""The margin waterfall: from revenue to net profit, each step a bar from the running total (costs down, income up), subtotals (EBITDA,
profit before tax) and the start and end standing on zero. Values are usually % of revenue, so the bars read as margins.

Wide: columns left to right with the step names under them. Narrow: the same steps as rows top to bottom with the names on the left
(the column labels would not fit a 5 in width; nothing is shortened or left out). A step's sign is printed (+ / −), so colour is never
the only cue. A subtotal that does not equal the steps before it (figures as filed, rounded) is drawn as filed and the gap printed under
the picture; a step with no figure is dropped and named, and the subtotals after it say "as filed"."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import (
    money_unit,
    Label,
    axis_labels,
    draw_axis_labels,
    drop,
    fmt,
    frame,
    names_note,
    narrow,
    note,
    place_labels,
    show,
    x_axis,
    y_axis,
    zero_domain,
)

TOL = 0.15


def _signed(v: float, unit: str, dp: int, display: str | None) -> str:
    if display:
        return display
    s = fmt(abs(v), unit, dp)
    return f"+{s}" if v > 0 else f"−{s}" if v < 0 else s


def margin_waterfall(steps: list[dict], *, w: float, h: float, unit: str = "%", dp: int = 1, title: str = "",
                     how: str = "Start at revenue; each step takes away a cost or adds income; dark bars are totals standing on zero.",
                     vid: str = "waterfall") -> Scene:
    """steps: [{"name", "value", "kind": "total" | "delta", "display"}], the first a total (revenue, 100%)."""
    sc, box = frame("waterfall", w, h, title, how, vid)
    shown, gaps = [], []
    run = None
    missing = False
    for s in steps:
        if s.get("value") is None:
            drop(sc, s["name"], "no figure filed for the step")
            missing = True
            continue
        if s.get("kind") == "total":
            if run is not None and abs(run - s["value"]) > TOL and not missing:
                gaps.append(f"{s['name']} as filed is {fmt(s['value'], unit, dp)}; the steps before it add to {fmt(run, unit, dp)}")
            run = s["value"]
            shown.append({**s, "a": 0.0, "b": s["value"]})
        else:
            if run is None:
                drop(sc, s["name"], "a step before any total")
                continue
            shown.append({**s, "a": run, "b": run + s["value"]})
            run += s["value"]
    sc.meta["gaps"] = gaps
    box = note(sc, box, " ".join(g + "." for g in gaps) if gaps else "")
    box = note(sc, box, names_note("No figure", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    lo, hi = zero_domain([v for s in shown for v in (s["a"], s["b"])])
    size = tk.SMALL
    lab_h = ms.lh(size)
    texts = [show(s["value"], s.get("display"), unit, dp) if s.get("kind") == "total" else _signed(s["value"], unit, dp, s.get("display"))
             for s in shown]

    def fill(s):
        if s.get("kind") == "total":
            return tk.category(0), "cat:0"
        return (tk.C["up"], "up") if s["value"] >= 0 else (tk.C["down"], "down")

    labels = []
    if not narrow(w):
        slot_guess = (box.w - 0.6) / len(shown)
        ax = axis_labels([s["name"] for s in shown], slot_guess, size)
        rows, n0 = ax["rows"], len(sc.items)
        # deep206deck: a money axis says its amounts in their words (a total's display is the amount; a step's is signed)
        axis_u = money_unit([{"value": abs(st["value"]), "display": str(st.get("display") or "").lstrip("+−-")} for st in shown]) or unit
        # rel247 (the live IndiGo deck: "Other income and one-offs" took two lines under its true slot, narrower than the guess, and ran into the
        # page's foot): the names' own height at the slot the value axis leaves is kept for them, however many lines that is
        while True:
            ax_h = rows * lab_h + tk.S1
            px0, Y, _ = y_axis(sc, Box(box.x, box.y + lab_h, box.w, box.h - ax_h - lab_h), lo, hi, axis_u, vid)
            slot = (box.right - px0) / len(shown)
            ax = axis_labels([s["name"] for s in shown], slot, size)
            if ax["rows"] <= rows:
                break
            rows = ax["rows"]
            del sc.items[n0:]
        draw_axis_labels(sc, ax, px0, slot, box.bottom - ax_h + tk.S1, size, vid)
        bw = slot * 0.6
        for i, s in enumerate(shown):
            cx = px0 + slot * (i + 0.5)
            y0, y1 = sorted((Y(s["a"]), Y(s["b"])))
            col, role = fill(s)
            sc.rect(cx - bw / 2, y0, bw, max(y1 - y0, 0.002), col, role=role, tip=f"{s['name']}: {texts[i]}")
            if i + 1 < len(shown) and shown[i + 1].get("kind") != "total":
                sc.line(cx + bw / 2, Y(s["b"]), cx + slot - bw / 2, Y(s["b"]), tk.C["muted"], 0.5, dash=[0.03, 0.03], role="connector")
            spots = [(cx, y0 - lab_h - 0.01, "center"), (cx, y1 + 0.01, "center"), (cx, y0 - 2 * lab_h, "center")]
            if y0 - lab_h - 0.01 < Y(0) < y0 - 0.005:          # ov r1 (Bon Natural Life: "$0.4 m" struck through by the line at zero): a step just under zero has its amount below it
                spots = [spots[1], *spots[:1], spots[2]]
            labels.append(Label(texts[i], size, (cx, y0), spots, role="value", group=f"{vid}:values"))
        sc.meta["axis"] = ax["mode"]
        sc.meta["orientation"] = "columns"
        place_labels(sc, labels, area=box)
        return sc
    # narrow: rows
    nw = min(max(ms.width(s["name"], size) for s in shown) + tk.S2, box.w * 0.38)
    py1, X, _ = x_axis(sc, Box(box.x + nw, box.y, box.w - nw, box.h), lo, hi, unit, vid, n=3)
    slot = (py1 - box.y) / len(shown)
    bh = max(0.08, min(0.3, slot * 0.6))
    for i, s in enumerate(shown):
        cy = box.y + slot * (i + 0.5)
        nh = len(ms.wrap(s["name"], size, nw - tk.S1)) * lab_h
        sc.text(box.x, cy - nh / 2, nw - tk.S1, s["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        x0, x1 = sorted((X(s["a"]), X(s["b"])))
        col, role = fill(s)
        sc.rect(x0, cy - bh / 2, max(x1 - x0, 0.002), bh, col, role=role, tip=f"{s['name']}: {texts[i]}")
        if i + 1 < len(shown) and shown[i + 1].get("kind") != "total":
            sc.line(X(s["b"]), cy + bh / 2, X(s["b"]), cy + slot - bh / 2, tk.C["muted"], 0.5, dash=[0.03, 0.03], role="connector")
        tw = ms.width(texts[i], size)
        labels.append(Label(texts[i], size, (x1, cy), [(x1 + tk.S1, cy - lab_h / 2, "left"), (x0 - tk.S1, cy - lab_h / 2, "right"),
                                                        (x0 + (x1 - x0 - tw) / 2, cy - lab_h / 2, "left")], role="value",
                            group=f"{vid}:values"))
    sc.line(X(0), box.y, X(0), py1, tk.C["ink2"], 0.75, role="zero")
    sc.meta["orientation"] = "rows"
    place_labels(sc, labels, area=Box(box.x + nw, box.y, box.w - nw, py1 - box.y))
    return sc
