import { useMemo, useState, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { squarify, type Rect } from "../../lib/heatmap";
import { sizeOf, tileWords, type Held, type SizeBy } from "../../lib/fundBook";
import { useSize } from "../viz";
import "./fund.css";

export type ColourBy = "moved" | "kind" | "share";
const TONE = { new: "up", added: "up", cut: "down", same: "flat", unknown: "none" } as const;
/** The colour a tile takes: what the month did, its kind (`step`: the kind's place in the fund), or whether its share grew. */
export function tone(x: Held, by: ColourBy, step: (group: string) => number): string {
  if (by === "kind") return `k${Math.min(7, step(x.group))}`;
  if (by === "moved") return TONE[x.moved];
  const d = x.prevPct == null ? null : x.pct - x.prevPct;
  return d == null ? (x.moved === "new" ? "up" : "none") : Math.abs(d) < 0.005 ? "flat" : d > 0 ? "up" : "down";
}

const GAP = 3, HEAD = 22, TIP = 260;
// places and lengths that are the data itself
const tall = (h: number): CSSProperties => ({ height: h });
const headAt = (b: Rect): CSSProperties => ({ left: b.x + 2, top: b.y, width: Math.max(0, b.w - 6) });
const long = (from: number, share: number): CSSProperties => ({ marginLeft: `${from}%`, width: `${share}%` });
const tipAt = (b: Rect, w: number, h: number): CSSProperties => ({ width: Math.min(TIP, w), left: Math.max(0, Math.min(w - TIP, b.x)),
  ...(b.y > h / 2 ? { bottom: h - b.y + 6, top: "auto" } : { top: Math.min(h - 40, b.y + b.h + 4) }) });
let pen: CanvasRenderingContext2D | null | undefined;
function wide(text: string, px: number, weight: number): number {
  if (pen === undefined) pen = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
  if (!pen) return text.length * px * 0.6;
  pen.font = `${weight} ${px}px ${getComputedStyle(document.body).fontFamily}`;
  return pen.measureText(text).width;
}

/** What a fund holds, a tile each as big as its share of the fund. A tile names itself when its name fits whole, else by its ticker, else not at all: the tables under
 * the picture list them all. */
export function HoldMap({ items, size, colour, group, step, label, figure, tip, height }: { items: Held[]; size: SizeBy; colour: ColourBy; group: "none" | "kind" | "note"; step: (group: string) => number; label: string;
  figure: (x: Held) => string; tip: (x: Held) => ReactNode; height?: number }) {
  const [ref, { w }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<{ x: Held; box: Rect } | null>(null);
  const h = height ?? (w && w < 640 ? Math.min(620, Math.max(380, 300 + items.length * 3)) : 330);
  const drawn = useMemo(() => {
    if (!w) return [];
    const some = items.map((x) => ({ x, v: sizeOf(x, size) ?? 0 })).filter((r) => r.v > 0).sort((a, b) => b.v - a.v);
    const groups = new Map<string, typeof some>();
    for (const r of some) { const k = group === "none" ? "" : group === "kind" ? r.x.kind : r.x.note || r.x.kind; groups.set(k, [...(groups.get(k) ?? []), r]); }
    const list = [...groups].map(([name, rows]) => ({ name, rows, total: rows.reduce((n, r) => n + r.v, 0) })).sort((a, b) => b.total - a.total);
    const boxes = squarify(list.map((g) => g.total), { x: 0, y: 0, w, h });
    return list.map((g, i) => {
      const box = boxes[i], head = g.name && box.w >= 70 && box.h >= 56 ? HEAD : 0;
      const tiles = squarify(g.rows.map((r) => r.v), { x: box.x, y: box.y + head, w: box.w, h: box.h - head });
      return { name: g.name, box, head, tiles: g.rows.map((r, j) => ({ x: r.x, box: tiles[j] })) };
    });
  }, [items, size, group, w, h]);
  const over = (x: Held, box: Rect) => ({ onPointerEnter: () => setAt({ x, box }), onPointerDown: (e: PointerEvent) => { if (e.pointerType !== "mouse") setAt({ x, box }); } });
  return (
    <div className="hold-map" ref={ref} role="group" aria-label={label} style={tall(h)} onPointerLeave={() => setAt(null)} data-testid="hold-map">
      {drawn.map((g) => (
        <div key={g.name || "all"}>
          {g.head > 0 && <span className="hold-head" style={headAt(g.box)}>{g.name}</span>}
          {g.tiles.map(({ x, box }) => {
            const bw = Math.max(1, box.w - GAP), bh = Math.max(1, box.h - GAP), room = bw - 15;
            const says = bh >= 26 && room > 18 ? tileWords(x.name, x.symbol, (t) => wide(t, 13, 600) <= room, bh >= 46) : null;
            const f = figure(x), under = says && bh >= 26 + says.length * 18 && wide(f, 13, 400) <= room;
            const look = { className: "hold-tile", "data-tone": tone(x, colour, step), "data-id": x.id, "data-bare": says ? undefined : "", "aria-label": `${x.name}, ${f}`, style: { left: box.x, top: box.y, width: bw, height: bh }, ...over(x, box) };
            const words = <>{says?.map((t) => <b key={t}>{t}</b>)}{under && <span>{f}</span>}</>;
            return x.symbol && bw >= 26 && bh >= 26 ? <Link key={x.id} to={`/research/IN/${encodeURIComponent(x.symbol)}`} tabIndex={-1} {...look}>{words}</Link> : <span key={x.id} role="img" {...look}>{words}</span>;
          })}
        </div>
      ))}
      {at && <div className="viz-tip hold-tip" role="status" style={tipAt(at.box, w, h)}>{tip(at.x)}</div>}
    </div>
  );
}

/** A list of bars: a word, its bar, its figure. */
export function Bars({ rows, label, cols }: { rows: { name: string; pct: number; n?: number }[]; label: string; /** as many beside each other as fit, for a card of the whole width */ cols?: boolean }) {
  const most = Math.max(0.01, ...rows.map((r) => r.pct));
  return (
    <ul className="hold-bars" aria-label={label} data-cols={cols ? "" : undefined}>
      {rows.map((r) => <li key={r.name}><span>{r.name}{r.n != null && <small>{r.n}</small>}</span><i style={long(0, Math.max(0, (r.pct / most) * 100))} aria-hidden="true" /><b>{r.pct.toFixed(r.pct && Math.abs(r.pct) < 0.1 ? 2 : 1).replace("-", "−")}%</b></li>)}
    </ul>
  );
}

/** Returns side by side, a period a row: the fund, its index and the average fund of its kind, drawn from the same zero; the fund's own figure stands at the row's end. */
export function ReturnBars({ rows, names }: { rows: { period: string; fund: number | null; bench: number | null; cat: number | null; n: number | null }[]; names: { bench: string; cat: string } }) {
  const all = rows.flatMap((r) => [r.fund, r.bench, r.cat]).filter((v): v is number => v != null), hi = Math.max(0.01, ...all), lo = Math.min(0, ...all), zero = (-lo / (hi - lo)) * 100, most = Math.max(...rows.map((r) => r.n ?? 0));
  const say = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
  const bar = (k: "fund" | "bench" | "cat", v: number | null, none: string) => (
    <span className="ret-row" data-k={k} data-down={v != null && v < 0 ? "" : undefined}>{v == null ? <em>{none}</em> : <><i style={long(v < 0 ? zero - (-v / (hi - lo)) * 100 : zero, (Math.abs(v) / (hi - lo)) * 100)} aria-hidden="true" />{k !== "fund" && <b>{say(v)}</b>}</>}</span>
  );
  return (
    <>
      <ul className="ret-bars" aria-label="Return a year, beside the benchmark and the category">
        {rows.map((r) => <li key={r.period}><span>{r.period}</span><div>{bar("fund", r.fund, "No figure")}{bar("bench", r.bench, "No index figure")}{r.cat != null && bar("cat", r.cat, "")}</div><strong data-tone={r.fund == null ? undefined : r.fund < 0 ? "down" : "up"}>{r.fund == null ? "–" : say(r.fund)}</strong></li>)}
      </ul>
      <p className="hold-key"><span data-k="fund">This fund</span><span data-k="bench">{names.bench}</span><span data-k="cat">{names.cat}{most > 0 && `, of ${most}`}</span></p>
    </>
  );
}
