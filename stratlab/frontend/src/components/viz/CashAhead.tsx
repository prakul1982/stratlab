import { useMemo, useState, type PointerEvent } from "react";
import type { CashYear } from "../../lib/dcfPicture";
import { useSize } from "./useSize";
import "./cashahead.css";

/** Cash filed and cash to come, a bar a year: a filed year is grey, a year ahead is an outline of its cash with what it is worth today solid inside, and everything after the last
 * year is one bar at the end. Cash below nothing hangs under the line. */
export function CashAhead({ years, later, laterName, say, label, cashName }: { years: CashYear[]; later: number; laterName: string; say: (v: number) => string; label: string; /** what a bar is: "Free cash flow" */ cashName: string }) {
  const [box, { w, h }] = useSize<HTMLDivElement>(), [at, setAt] = useState<number | null>(null), n = years.length + 1;
  const d = useMemo(() => {
    if (w < 120 || h < 80) return null;
    const vs = [...years.flatMap((y) => [y.cash, y.today ?? 0]), later], top = Math.max(0, ...vs), low = Math.min(0, ...vs), span = top - low || 1, foot = 24, head = 8, ih = h - head - foot - (low < 0 ? 6 : 0);
    const slot = w / n, bw = Math.max(4, Math.min(slot * 0.84, 48));
    return { slot, bw, X: (i: number) => slot * i + slot / 2, Y: (v: number) => head + (top - v) / span * ih, every: Math.max(1, Math.ceil(30 / slot)) };
  }, [years, later, w, h, n]);
  const move = (e: PointerEvent) => { if (d) setAt(Math.max(0, Math.min(n - 1, Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left) / d.slot)))); };
  const bar = (i: number, v: number, cls: string) => { const a = d!.Y(Math.max(0, v)), z = d!.Y(Math.min(0, v)); return <rect className={cls} x={d!.X(i) - d!.bw / 2} y={a} width={d!.bw} height={Math.max(1, z - a)} rx="2" />; };
  const on = at == null ? null : years[at], words = say(later), end = d ? d.X(n - 1) - d.bw / 2 - 7 : 0;
  // the last bar's figure stands beside its top, unless the year's bars before it reach up to there
  const free = d ? years.slice(-Math.ceil((words.length * 7.4 + 12) / d.slot)).every((y) => d.Y(Math.max(0, y.cash)) > d.Y(Math.max(0, later)) + 20) : false;
  return (
    <div className="viz-ahead" ref={box} data-testid="cash-ahead" data-n={years.length}>
      {d && (
        <svg width={w} height={h} role="img" aria-label={label} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          {years.map((y, i) => (
            <g key={y.id} data-on={at === i ? "" : undefined}>
              {y.ahead ? <>{bar(i, y.cash, "cash")}{bar(i, y.today ?? 0, "today")}</> : bar(i, y.cash, "filed")}
              {(d.every === 1 || (years.length - i) % d.every === 0) && <text x={d.X(i)} y={h - 5} textAnchor="middle">{y.short}</text>}
            </g>))}
          <g data-on={at === n - 1 ? "" : undefined}>{bar(n - 1, later, "later")}<text x={Math.min(w - 16, d.X(n - 1))} y={h - 5} textAnchor="middle">Later</text></g>
          {free && <text className="n" x={end} y={d.Y(Math.max(0, later)) + 13} textAnchor="end">{words}</text>}
          <line x1="0" x2={w} y1={d.Y(0)} y2={d.Y(0)} />
        </svg>)}
      {d && at != null && (
        <div className="viz-tip" style={d.X(at) > w / 2 ? { right: w - d.X(at) + d.slot / 2 + 6 } : { left: d.X(at) + d.slot / 2 + 6 }}>
          {on ? <><b>{on.id}</b><span>{cashName} <strong>{say(on.cash)}</strong></span>{on.today != null && <span>Worth today <strong>{say(on.today)}</strong></span>}</> : <><b>{laterName}</b><span>Worth today <strong>{words}</strong></span></>}
        </div>)}
    </div>
  );
}
