import { useId, useMemo, useState, type PointerEvent } from "react";
import { fmtDate, price } from "../../lib/format";
import { clearSpot, yearFacts, yearWords, type Point } from "../../lib/viz";
import { useSize } from "./useSize";

const PAD = { top: 18, bottom: 26, mid: 22 };

/** A share's year in one line: its high and its low on the days they came, the 200-day average, and where it is now. The box's height is the page's
 * (viz.css), held while the prices load, so nothing under it moves. */
export function YearLine({ points, name, currency, low, high, tone, failed }: { points: Point[] | null; name: string; currency: string; low?: number | null; high?: number | null;
  /** the day's move, for the last dot */ tone?: "up" | "down"; failed?: boolean }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const grad = useId();
  const f = useMemo(() => (points ? yearFacts(points, low, high) : null), [points, low, high]);
  const draw = useMemo(() => {
    if (!points || !f || w < 40 || h < 60) return null;
    const n = points.length, lo = f.min, span = f.max - lo || 1;
    const X = (i: number) => i / (n - 1) * w, Y = (v: number) => PAD.top + (1 - (v - lo) / span) * (h - PAD.top - PAD.bottom - PAD.mid);
    const ys = points.map((p) => Y(p.c));
    const hiX = X(f.hi.i), loX = X(f.lo.i);
    const avgY = f.avg200 ? Y(f.avg200) : null;
    const spot = avgY != null && avgY > 8 && avgY < h - PAD.bottom ? clearSpot(ys, avgY, Math.min(0.32, 90 / w), [{ x: hiX / w, y: Y(f.hi.v) }, { x: loX / w, y: Y(f.lo.v) + 18 }]) : null;
    // the months under the line: as many as fit, never one cut by the edge
    const months: { x: number; t: string }[] = [];
    points.forEach((p, i) => { if (i && p.t.slice(0, 7) !== points[i - 1].t.slice(0, 7)) months.push({ x: X(i), t: new Date(`${p.t.slice(0, 10)}T00:00:00Z`).toLocaleString("en", { month: "short", timeZone: "UTC" }) }); });
    const every = Math.max(1, Math.ceil(months.length / Math.max(2, Math.floor(w / 90))));
    return { X, Y, ys, line: points.map((_, i) => `${X(i).toFixed(1)},${ys[i].toFixed(1)}`).join(" "), hiX, loX, avgY, spot, months: months.filter((m, i) => i % every === 0 && m.x > 14 && m.x < w - 14) };
  }, [points, f, w, h]);
  const move = (e: PointerEvent) => {
    if (!points || !w) return;
    const r = e.currentTarget.getBoundingClientRect();
    setAt(Math.max(0, Math.min(points.length - 1, Math.round((e.clientX - r.left) / r.width * (points.length - 1)))));
  };
  const side = (x: number) => (x > w - 96 ? "end" : x < 96 ? "start" : "middle");
  const hiSide = draw ? (draw.hiX > w - 130 ? "end" : "start") : "start";
  return (
    <div className="viz-year" ref={box} data-testid="year-line">
      {!points && !failed && <span className="viz-wait" role="img" aria-label="Loading the year's prices" />}
      {(failed || (points && !f)) && <p className="k-note viz-none">{failed ? "The year's prices couldn't be read just now." : "Not enough trading days to draw its year yet."}</p>}
      {draw && f && points && (
        <svg width={w} height={h} role="img" aria-label={yearWords(name, f, points, currency)} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          <defs><linearGradient id={grad} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="var(--ink)" stopOpacity=".13" /><stop offset="1" stopColor="var(--ink)" stopOpacity="0" /></linearGradient></defs>
          <polygon points={`0,${h - PAD.bottom} ${draw.line} ${w},${h - PAD.bottom}`} fill={`url(#${grad})`} />
          {draw.avgY != null && draw.spot && f.avg200 && <>
            <line className="viz-avg" x1="0" x2={w} y1={draw.avgY} y2={draw.avgY} />
            <text x={draw.spot.x * w} y={draw.avgY + (draw.spot.above ? -8 : 17)} textAnchor="middle">200-day average {price(f.avg200, currency, 0)}</text>
          </>}
          <polyline className="viz-line" points={draw.line} />
          <circle className="viz-dot" cx={draw.hiX} cy={draw.Y(f.hi.v)} r="3" />
          <text x={draw.hiX + (hiSide === "end" ? -9 : 9)} y={draw.Y(f.hi.v) + 4} textAnchor={hiSide}>High {price(f.hi.v, currency)}</text>
          <circle className="viz-dot" cx={draw.loX} cy={draw.Y(f.lo.v)} r="3" />
          <text x={side(draw.loX) === "end" ? Math.min(w, draw.loX + 4) : side(draw.loX) === "start" ? Math.max(0, draw.loX - 4) : draw.loX} y={draw.Y(f.lo.v) + 18} textAnchor={side(draw.loX)}>Low {price(f.lo.v, currency)}</text>
          <circle className={`viz-now${tone ? ` ${tone}` : ""}`} cx={w - 1} cy={draw.ys[draw.ys.length - 1]} r="4" />
          {draw.months.map((m) => <text key={m.x} x={m.x} y={h - 6} textAnchor="middle">{m.t}</text>)}
          {at != null && <g className="viz-cross"><line x1={draw.X(at)} x2={draw.X(at)} y1={0} y2={h - PAD.bottom} /><circle cx={draw.X(at)} cy={draw.ys[at]} r="4" /></g>}
        </svg>
      )}
      {draw && points && at != null && (
        <div className="viz-tip" style={draw.X(at) > w / 2 ? { right: w - draw.X(at) + 10 } : { left: draw.X(at) + 10 }}>
          <b>{price(points[at].c, currency)}</b><span>{fmtDate(points[at].t.slice(0, 10))}</span>
        </div>
      )}
    </div>
  );
}
