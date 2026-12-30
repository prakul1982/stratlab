import { useMemo, useState, type PointerEvent, type ReactNode } from "react";
import { trueSteps } from "../../lib/chartFormat";
import { dayMarks } from "../../lib/lines";
import { niceStep } from "../../lib/scatter";
import { useSize } from "./useSize";
import "./runbars.css";

export interface RunBar { id: string; /** the day it stands on */ day: string; value: number; /** up, down, s1 to s4, muted */ tone: string }

/** A running result as a line, and every step of it as its own bar underneath, on the same places across (a journal's trades, an options test's expiries). `before`: what
 * came ahead of the first bar. `dated`: the bars stand in the order of their days, so the months are marked under them. `more`: other lines over the same bars. Pointing or pressing says a bar's facts. */
export function RunBars({ bars, before = 0, dated = true, fmt, mark, tip, label, testId = "run-bars", shade }: { bars: RunBar[]; before?: number; dated?: boolean; fmt: (v: number) => string; /** the scale's own marks */ mark?: (v: number) => string;
  tip: (id: string, sum: number) => ReactNode; label: string; testId?: string; /** from this bar on stands on a tint, named at its top */ shade?: { from: number; label: string } }) {
  const [box, { w, h }] = useSize<HTMLDivElement>(), [at, setAt] = useState<number | null>(null);
  const d = useMemo(() => {
    if (w < 80 || h < 120 || !bars.length) return null;
    let sum = before;
    const run = [before, ...bars.map((b) => (sum += b.value))], say = mark ?? fmt, foot = 24, gap = 18, low = Math.round((h - foot) * 0.27), high = h - foot - low - gap;
    let lo = Math.min(0, ...run), hi = Math.max(0, ...run);
    const pad = (hi - lo || 1) * 0.06, ticks = trueSteps((n) => { const step = niceStep(hi - lo + pad, n), out: number[] = []; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(Number(v.toPrecision(10))); return out; }, Math.max(2, Math.floor(high / 62)), say);
    if (lo < 0) lo -= pad;
    hi += pad;
    const left = Math.ceil(Math.max(...ticks.map((t) => say(t).length)) * 7.2) + 10, iw = w - left - 4, bw = iw / bars.length;
    const X = (i: number) => left + i * bw, Y = (v: number) => 18 + (hi - v) / (hi - lo) * (high - 18);
    const up = Math.max(0, ...bars.map((b) => b.value)), down = Math.max(0, ...bars.map((b) => -b.value)), one = (low - 2) / (up + down || 1), zero = high + gap + up * one;
    // the end's own figure stands clear of the line over its whole width: over the highest of it there, or under the lowest when there is no room above
    const words = fmt(run[run.length - 1]).length * 8.2 + 10, near = run.map((v, i) => [X(i), Y(v)]).filter(([x], i) => x > w - 8 - words - bw || i === run.length - 1).map(([, y]) => y), top = Math.min(...near), low1 = Math.max(...near);
    const endAt = top - 10 > 12 ? top - 10 : low1 + 20 < high + 8 ? low1 + 20 : 12;
    const free = !shade || endAt > 34 || X(shade.from) + 14 + shade.label.length * 7 < w - words;      // the tint's own name gives way to the end's figure
    return { free, endAt, run, ticks, say, left, X, Y, bw, zero, one, high, line: run.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(""), marks: dated && bars.length > 1 ? dayMarks(bars.map((b) => b.day), iw) : [] };
  }, [bars, before, dated, w, h, shade?.from, shade?.label]); // eslint-disable-line react-hooks/exhaustive-deps
  const move = (e: PointerEvent) => { if (!d) return; const r = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(bars.length - 1, Math.floor((e.clientX - r.left - d.left) / d.bw)))); };
  const n = bars.length, end = d?.run[n] ?? 0, thin = d ? Math.min(d.bw * 0.22, 3) : 0;
  return (
    <div className="viz-run" ref={box} data-testid={testId} data-n={n}>
      {d && (
        <svg width={w} height={h} role="img" aria-label={label} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          {shade && shade.from > 0 && shade.from < n && <g className="viz-shade"><rect x={d.X(shade.from)} y={0} width={w - 4 - d.X(shade.from)} height={h - 24} />{d.free && <text x={d.X(shade.from) + 8} y={14}>{shade.label}</text>}</g>}
          {d.ticks.map((t) => <g key={t}><line className={t ? "viz-grid" : "viz-zero"} x1={d.left} x2={w} y1={d.Y(t)} y2={d.Y(t)} /><text x={d.left - 8} y={d.Y(t) + 4} textAnchor="end">{d.say(t)}</text></g>)}
          <line className="viz-zero" x1={d.left} x2={w} y1={d.zero} y2={d.zero} />
          {at != null && <rect className="viz-run-on" x={d.X(at)} y={0} width={Math.max(1, d.bw)} height={h - 24} />}
          {bars.map((b, i) => { const s = Math.max(1, Math.abs(b.value) * d.one); return <rect key={b.id} className={`viz-run-b ${b.tone}`} x={d.X(i) + thin / 2} width={Math.max(0.7, Math.min(56, d.bw - thin))} y={b.value < 0 ? d.zero : d.zero - s} height={s} rx={d.bw > 5 ? 1.5 : 0} />; })}
          <path className="viz-l s1" d={d.line} />
          <circle className="viz-lend" cx={d.X(n)} cy={d.Y(end)} r="4" />
          <text className="viz-run-end" x={w - 8} y={d.endAt} textAnchor="end">{fmt(end)}</text>
          {d.marks.map((m) => <text key={m.i} x={d.X(m.i)} y={h - 5} textAnchor={m.i ? "middle" : "start"}>{m.text}</text>)}
        </svg>)}
      {d && at != null && <div className="viz-tip" style={d.X(at) > w / 2 ? { right: w - d.X(at) + 10 } : { left: d.X(at + 1) + 10 }}>{tip(bars[at].id, d.run[at + 1])}</div>}
    </div>
  );
}
