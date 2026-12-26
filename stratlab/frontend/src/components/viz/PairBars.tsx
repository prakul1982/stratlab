import { useMemo, useState, type PointerEvent } from "react";
import { useSize } from "./useSize";
import "./pairbars.css";

/** `base`: the tall bar (sales); `over`: the one drawn in front of it from the same line of nothing (profit, or a loss under the line). A period with no figure keeps its place. */
export interface PairBar { id: string; base: number | null; over?: number | null; /** the figure over the bar */ text: string; /** the same, shorter, for a phone */ short?: string; /** the whole of it, for the box that follows the pointer */ facts: [string, string][]; later?: boolean }

const wide = (s: string) => s.length * 7;
/** Two figures a period in one row of columns from one line of nothing: the whole and the part of it that was kept, or lost. The box's height is the page's. `solo`: the bars are one
 * measure of its own (a margin), drawn in the page's ink. A figure is written over each bar while there is room, then over every second one, the newest always. */
export function PairBars({ bars, label, solo, testId = "pair-bars" }: { bars: PairBar[]; label: string; solo?: boolean; testId?: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const d = useMemo(() => {
    if (w < 80 || h < 80 || !bars.length) return null;
    const all = bars.flatMap((b) => [b.base ?? 0, b.over ?? 0]), top = Math.max(0, ...all), low = Math.min(0, ...all), head = 22, foot = 24, ih = h - head - foot - (low < 0 ? 6 : 0), span = top - low || 1;
    const Y = (v: number) => head + (top - v) / span * ih, slot = w / bars.length, bw = Math.max(3, Math.min(slot * 0.84, 64));
    const long = Math.max(...bars.map((b) => wide(b.text))) + 6, shorter = Math.max(...bars.map((b) => wide(b.short ?? b.text))) + 6;
    const words = long <= slot ? "text" : "short", every = Math.max(1, Math.ceil((long <= slot ? long : shorter) / slot));
    const names = Math.max(1, Math.ceil((Math.max(...bars.map((b) => wide(b.id))) + 10) / slot));
    return { Y, slot, bw, X: (i: number) => slot * i + slot / 2, words, every, names, low };
  }, [bars, w, h]);
  const move = (e: PointerEvent) => { if (!d) return; const r = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(bars.length - 1, Math.floor((e.clientX - r.left) / d.slot)))); };
  const last = bars.length - 1, rect = (i: number, v: number, cls: string) => { const a = d!.Y(Math.max(0, v)), z = d!.Y(Math.min(0, v)); return <rect className={cls} x={d!.X(i) - d!.bw / 2} width={d!.bw} y={a} height={Math.max(v ? 1.5 : 0, z - a)} rx="2" />; };
  return (
    <div className="viz-pairs" ref={box} data-testid={testId} data-n={bars.length}>
      {d && (
        <svg width={w} height={h} role="img" aria-label={`${label}, ${bars[0].id} to ${bars[last].id}. Newest: ${bars[last].facts.map(([k, v]) => `${k} ${v}`).join(", ")}.`} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          {bars.map((b, i) => (
            <g key={b.id} data-on={at === i ? "" : undefined}>
              {b.base != null && rect(i, b.base, solo ? (b.base < 0 ? "loss" : "solo") : "base")}
              {b.over != null && rect(i, b.over, b.over < 0 ? "loss" : "kept")}
              {(last - i) % d.every === 0 && b.base != null && <text x={d.X(i)} y={d.Y(Math.max(0, b.base, b.over ?? 0)) - 7} textAnchor="middle" className="n">{d.words === "text" ? b.text : b.short ?? b.text}</text>}
              {(last - i) % d.names === 0 && <text x={Math.min(w - wide(b.id) / 2, Math.max(wide(b.id) / 2, d.X(i)))} y={h - 5} textAnchor="middle">{b.id}</text>}
            </g>))}
          <line className="zero" x1="0" x2={w} y1={d.Y(0)} y2={d.Y(0)} />
        </svg>)}
      {d && at != null && (
        <div className="viz-tip" style={d.X(at) > w / 2 ? { right: w - d.X(at) + d.slot / 2 + 6 } : { left: d.X(at) + d.slot / 2 + 6 }}>
          <b>{bars[at].id}</b>{bars[at].facts.map(([k, v]) => <span key={k}>{k} <strong>{v}</strong></span>)}
        </div>)}
    </div>
  );
}
