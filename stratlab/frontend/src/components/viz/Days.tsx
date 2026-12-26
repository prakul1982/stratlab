import { useId, useMemo, useState, type PointerEvent, type ReactNode } from "react";
import { useSize } from "./useSize";
import { dayTicks } from "../../lib/vizMarks";
import type { Tone } from "./Plot";
import "./plot.css";

type Values = (number | null | undefined)[];
export interface DayLine { values: Values; tone: Tone; /** filled down to nothing */ area?: boolean; /** said at the line's end */ end?: string; /** under it */ sub?: string }
export interface DayBar { values: Values; /** "sign": green above, red below */ tone: Tone | "sign" }

/** One picture over a row of trading days (Release 241): lines, bars up and down from nothing, or both. The day under the pointer says its own figures.
 * The box's height is the page's own (a class). A day with no figure is left out: the line breaks there. */
export function DayPlot({ days, lines = [], bars = [], lo, hi, marks = [], tip, label, className, testId, clip }: { days: string[] | null; lines?: DayLine[]; bars?: DayBar[]; lo?: number; hi?: number;
  /** lines across, each with its words at the right */ marks?: { v: number; label?: string }[]; tip: (i: number) => ReactNode; label: string; className?: string; testId?: string;
  /** a day past this share of the largest others is cut there, so one rare day doesn't flatten the rest */ clip?: boolean }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<number | null>(null);
  const id = useId();
  const d = useMemo(() => {
    if (!days || days.length < 2 || w < 60 || h < 40) return null;
    const n = days.length, foot = 24, top = 8;
    const nums = [...lines, ...bars].flatMap((s) => s.values.filter((v): v is number => v != null && Number.isFinite(v)));
    const zero = bars.length > 0 || lines.some((l) => l.area);
    let a = lo ?? Math.min(...nums, zero ? 0 : Infinity), b = hi ?? Math.max(...nums, zero ? 0 : -Infinity);
    if (clip && nums.length > 20) { const s = nums.map(Math.abs).sort((x, y) => x - y), cap = s[Math.floor(0.985 * (s.length - 1))] * 1.15; a = Math.max(a, -cap); b = Math.min(b, cap); }
    if (!nums.length || !Number.isFinite(a) || !Number.isFinite(b)) return null;
    if (b === a) b = a + 1;
    const gap = lines.some((l) => l.end) ? Math.max(...lines.map((l) => Math.max(l.end?.length ?? 0, l.sub?.length ?? 0) * 7.4)) + 10 : 0, W = w - gap;
    const X = (i: number) => (i + 0.5) / n * W, Y = (v: number) => top + (1 - (Math.max(a, Math.min(b, v)) - a) / (b - a)) * (h - top - foot);
    const base = Y(Math.max(a, Math.min(b, 0)));
    const runs = (vs: Values) => { const out: [number, number][][] = []; let cur: [number, number][] = []; vs.forEach((v, i) => { if (v == null || !Number.isFinite(v)) { if (cur.length) out.push(cur); cur = []; } else cur.push([X(i), Y(v)]); }); if (cur.length) out.push(cur); return out; };
    const str = (r: [number, number][]) => r.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
    const slot = W / n, bw = Math.max(0.7, Math.min(9, slot * (bars.length > 1 ? 0.8 / bars.length : 0.68)));
    // one path for each colour: a year of bars is two or three marks to draw, not five hundred
    const paths = bars.flatMap((s, k) => {
      const parts: Record<string, string> = {};
      s.values.forEach((v, i) => {
        if (!v || !Number.isFinite(v)) return;
        const t = s.tone === "sign" ? (v > 0 ? "up" : "down") : s.tone, x = X(i) + (k - (bars.length - 1) / 2) * bw - bw / 2, y = Y(v), y0 = Math.min(y, base), hgt = Math.max(1, Math.abs(y - base));
        parts[t] = `${parts[t] ?? ""}M${x.toFixed(1)} ${y0.toFixed(1)}h${bw.toFixed(1)}v${hgt.toFixed(1)}h${(-bw).toFixed(1)}z`;
      });
      return Object.entries(parts).map(([t, p]) => ({ t, p, k }));
    });
    // the words at the lines' ends, kept apart
    const ends = lines.flatMap((l) => { let i = l.values.length - 1; while (i >= 0 && l.values[i] == null) i--; return l.end && i >= 0 ? [{ t: l.end, sub: l.sub, tone: l.tone, y: Y(l.values[i]!) }] : []; }).sort((p, q) => p.y - q.y);
    for (let i = 1; i < ends.length; i++) { const room = ends[i - 1].sub ? 36 : 17; if (ends[i].y - ends[i - 1].y < room) ends[i].y = ends[i - 1].y + room; }
    { const last = ends[ends.length - 1], over = last ? last.y + (last.sub ? 22 : 4) - (h - 4) : 0; if (over > 0) for (const e of ends) e.y -= over; }
    return { n, W, X, Y, base, paths, ends, lines: lines.map((l) => ({ ...l, runs: runs(l.values).map((r) => ({ line: str(r), fill: l.area ? `${r[0][0].toFixed(1)},${base} ${str(r)} ${r[r.length - 1][0].toFixed(1)},${base}` : null })) })),
      ticks: dayTicks(days, W), marks: marks.filter((m) => m.v >= a && m.v <= b).map((m) => ({ ...m, y: Y(m.v) })), zero, foot };
  }, [days, lines, bars, lo, hi, marks, w, h, clip]);
  const at = (e: PointerEvent) => { if (!d) return; const r = e.currentTarget.getBoundingClientRect(); setOn(Math.max(0, Math.min(d.n - 1, Math.floor((e.clientX - r.left) / d.W * d.n)))); };
  const i = d && on != null && on < d.n ? on : null;
  return (
    <div ref={box} className={`viz-plot viz-days${className ? ` ${className}` : ""}`} data-testid={testId}>
      {days === null && <span className="viz-wait" role="img" aria-label={`Loading: ${label}`} />}
      {days !== null && !d && w > 0 && <p className="k-note viz-none">Not enough days to draw yet.</p>}
      {d && (
        <svg width={w} height={h} role="img" aria-label={label} data-n={d.n} onPointerMove={at} onPointerDown={at} onPointerLeave={() => setOn(null)}>
          {d.marks.map((m) => <line key={m.v} className="viz-grid" x1="0" x2={d.W} y1={m.y} y2={m.y} />)}
          {d.zero && <line className="viz-grid zero" x1="0" x2={d.W} y1={d.base} y2={d.base} />}
          {i != null && <rect className="viz-daybar-on" x={i / d.n * d.W} width={Math.max(1, d.W / d.n)} y="0" height={h - d.foot} />}
          {d.paths.map((p) => <path key={`${p.k}${p.t}`} className={`viz-daybar ${p.t}`} d={p.p} />)}
          {d.lines.map((l, k) => <g key={k} className={`viz-dayline ${l.tone}`}>
            {l.area && <defs><linearGradient id={`${id}${k}`} x1="0" x2="0" y1="0" y2="1"><stop className="viz-stop" offset="0" stopOpacity=".3" /><stop className="viz-stop" offset="1" stopOpacity=".08" /></linearGradient></defs>}
            {l.runs.map((r, j) => <g key={j}>{r.fill && <polygon points={r.fill} fill={`url(#${id}${k})`} />}<polyline points={r.line} /></g>)}
          </g>)}
          {d.marks.map((m) => m.label && <text key={m.v} className="viz-halo" x={d.W} y={m.y + (m.y < 20 ? 15 : -5)} textAnchor="end">{m.label}</text>)}
          {d.ticks.map((t) => <text key={t.i} x={t.x} y={h - 5} textAnchor="middle">{t.t}</text>)}
          {d.ends.map((e) => <text key={e.t} className={`viz-end ${e.tone}`} x={d.W + 8} y={e.y + 4}>{e.t}{e.sub && <tspan className="viz-end-sub" x={d.W + 8} dy="17">{e.sub}</tspan>}</text>)}
          {i != null && d.lines.map((l, k) => l.values[i] != null && <circle key={k} className={`viz-daydot ${l.tone}`} cx={d.X(i)} cy={d.Y(l.values[i]!)} r="4" />)}
        </svg>
      )}
      {d && i != null && <div className="viz-tip" role="status" style={d.X(i) > w / 2 ? { right: w - d.X(i) + 12, top: 0 } : { left: d.X(i) + 12, top: 0 }}>{tip(i)}</div>}
    </div>
  );
}
