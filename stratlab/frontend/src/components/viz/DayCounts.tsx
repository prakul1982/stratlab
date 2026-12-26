import { useMemo, useState, type ReactNode } from "react";
import type { Bin } from "../../lib/moodDays";
import { useSize } from "./useSize";
import "./plot.css";

/** Days counted by their move (Release 241): a bar for each step of the move, as tall as the days in it, the newest day's bar marked and named. */
export function DayCounts({ bins, last, tip, label, className, testId, fmt }: { bins: Bin[] | null; /** the newest day: its move and its words */ last: { v: number; words: string } | null; tip: (b: Bin) => ReactNode; label: string; className?: string; testId?: string; fmt: (v: number) => string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [on, setOn] = useState<number | null>(null);
  const d = useMemo(() => {
    if (!bins?.length || w < 60) return null;
    const top = 24, foot = 26, n = bins.length, most = Math.max(...bins.map((b) => b.days.length), 1), slot = w / n, step = bins[0].hi - bins[0].lo, reach = bins[n - 1].hi;
    const at = last ? Math.max(0, Math.min(n - 1, Math.floor(last.v / step) + n / 2)) : -1;
    // whole steps along the foot, as many as there is room for
    const by = [0.5, 1, 2, 5, 10].find((x) => (2 * reach / x + 1) * 52 <= w) ?? 10, marks: number[] = [];
    for (let v = -Math.floor(reach / by) * by; v <= reach + 1e-9; v += by) marks.push(v);
    return { n, slot, at, base: h - foot, bars: bins.map((b, i) => ({ x: i * slot, w: Math.max(1, slot - Math.min(2.5, slot * 0.18)), h: b.days.length ? Math.max(2, b.days.length / most * (h - top - foot)) : 0 })), marks: marks.map((v) => ({ v, x: (v + reach) / (2 * reach) * w })) };
  }, [bins, last, w, h]);
  const b = d && on != null && bins ? bins[on] : null;
  return (
    <div ref={box} className={`viz-plot viz-counts${className ? ` ${className}` : ""}`} data-testid={testId}>
      {bins === null && <span className="viz-wait" role="img" aria-label={`Loading: ${label}`} />}
      {d && bins && (
        <svg width={w} height={h} role="img" aria-label={label} data-n={bins.reduce((n, x) => n + x.days.length, 0)} onPointerLeave={() => setOn(null)}
          onPointerMove={(e) => setOn(Math.max(0, Math.min(d.n - 1, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left) / d.slot))))} onPointerDown={(e) => setOn(Math.max(0, Math.min(d.n - 1, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left) / d.slot))))}>
          <rect width={w} height={h} fill="transparent" />
          {d.bars.map((r, i) => <rect key={i} className={`viz-count${i === d.at ? (last!.v < 0 ? " down" : last!.v > 0 ? " up" : " now") : ""}${i === on ? " on" : ""}`} x={r.x} y={d.base - r.h} width={r.w} height={r.h} rx="1.5" />)}
          <line className="viz-grid zero" x1="0" x2={w} y1={d.base} y2={d.base} />
          {d.at >= 0 && <text className="viz-bold viz-halo" x={Math.max(20, Math.min(w - 20, d.bars[d.at].x + d.bars[d.at].w / 2))} y={d.base - d.bars[d.at].h - 8} textAnchor="middle">{last!.words}</text>}
          {d.marks.map((m) => <text key={m.v} x={m.x} y={h - 6} textAnchor={m.x < 12 ? "start" : m.x > w - 12 ? "end" : "middle"}>{fmt(m.v)}</text>)}
        </svg>
      )}
      {d && b && on != null && <div className="viz-tip" role="status" style={on > d.n / 2 ? { right: w - d.bars[on].x + 8, top: 0 } : { left: d.bars[on].x + d.slot + 8, top: 0 }}>{tip(b)}</div>}
    </div>
  );
}
