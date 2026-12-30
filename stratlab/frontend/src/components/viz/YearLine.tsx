import { useId, useMemo, useState, type PointerEvent } from "react";
import { fmtDate, price } from "../../lib/format";
import { fewerCandles, priceSteps, yearFacts, yearWords, type Point } from "../../lib/viz";
import { useSize } from "./useSize";

const PAD = { top: 18, bottom: 26, mid: 22 };
const monthOf = (t: string, o: Intl.DateTimeFormatOptions) => new Date(`${t.slice(0, 10)}T00:00:00Z`).toLocaleString("en", { ...o, timeZone: "UTC" });
/** The days named under the line: each month's first, each year's first over a few years, or the days themselves over a month or two; as many as fit, never one cut by the edge. */
function under(points: Point[], X: (i: number) => number, w: number): { x: number; t: string }[] {
  const n = points.length, all: { x: number; t: string }[] = [];
  if (n < 70) points.forEach((p, i) => { if (i % 5 === 2) all.push({ x: X(i), t: `${Number(p.t.slice(8, 10))} ${monthOf(p.t, { month: "short" })}` }); });
  else {
    const long = Date.parse(points[n - 1].t) - Date.parse(points[0].t) > 500 * 86_400_000, cut = long ? 4 : 7;
    points.forEach((p, i) => { if (i && p.t.slice(0, cut) !== points[i - 1].t.slice(0, cut)) all.push({ x: X(i), t: long ? p.t.slice(0, 4) : monthOf(p.t, { month: "short" }) }); });
  }
  const every = Math.max(1, Math.ceil(all.length / Math.max(2, Math.floor(w / 90))));
  return all.filter((m, i) => i % every === 0 && m.x > 22 && m.x < w - 22);
}

/** A share's price over a period, as a line or as candles: its high and its low on the days they came, the 200-day average as a dashed line (the page names it, where no line can run through the
 * words), the price in even steps at the right edge, and where it is now. The box's height is the page's (viz.css), held while the prices load, so nothing under it moves. */
export function YearLine({ points, name, currency, low, high, tone, failed, candles, over = "the past year" }: { points: Point[] | null; name: string; currency: string; low?: number | null; high?: number | null;
  /** the day's move, for the last dot */ tone?: "up" | "down"; failed?: boolean; candles?: boolean; /** what the points cover, in words */ over?: string }) {
  const [box, { w: full, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const grad = useId();
  const f = useMemo(() => (points ? yearFacts(points, low, high) : null), [points, low, high]);
  const draw = useMemo(() => {
    if (!points || !f || full < 40 || h < 60) return null;
    const dp = f.max >= 100 ? 0 : 2, say = (v: number) => v.toLocaleString(currency === "INR" ? "en-IN" : "en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
    const w = full - Math.max(...priceSteps(f.min, f.max).map((v) => say(v).length)) * 7.2 - 12;
    const n = points.length, lo = f.min, span = f.max - lo || 1;
    const X = (i: number) => i / (n - 1) * w, Y = (v: number) => PAD.top + (1 - (v - lo) / span) * (h - PAD.top - PAD.bottom - PAD.mid);
    const ys = points.map((p) => Y(p.c)), bars = candles ? fewerCandles(points, Math.floor(w / 5)) : [], slot = w / Math.max(1, bars.length);
    return { w, X, Y, ys, bars, slot, line: points.map((_, i) => `${X(i).toFixed(1)},${ys[i].toFixed(1)}`).join(" "), hiX: X(f.hi.i), loX: X(f.lo.i), avgY: f.avg200 ? Y(f.avg200) : null,
      steps: priceSteps(f.min, f.max).map((v) => ({ y: Y(v), t: say(v) })), months: under(points, X, w) };
  }, [points, f, full, h, candles, currency]);
  const move = (e: PointerEvent) => {
    if (!points || !draw) return;
    const r = e.currentTarget.getBoundingClientRect();
    setAt(Math.max(0, Math.min(points.length - 1, Math.round((e.clientX - r.left) / draw.w * (points.length - 1)))));
  };
  const w = draw?.w ?? 0, side = (x: number) => (x > w - 96 ? "end" : x < 96 ? "start" : "middle");
  const hiSide = draw ? (draw.hiX > w - 130 ? "end" : "start") : "start", hit = at != null && points && at < points.length ? at : null;
  return (
    <div className="viz-year" ref={box} data-testid="year-line" data-kind={candles ? "candles" : "line"}>
      {!points && !failed && <span className="viz-wait" role="img" aria-label="Loading the year's prices" />}
      {(failed || (points && !f)) && <p className="k-note viz-none">{failed ? "The year's prices couldn't be read just now." : "Not enough trading days to draw its year yet."}</p>}
      {draw && f && points && (
        <svg width={full} height={h} role="img" aria-label={yearWords(name, f, points, currency, over)} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          <defs><linearGradient id={grad} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="var(--blue)" stopOpacity=".2" /><stop offset="1" stopColor="var(--blue)" stopOpacity="0" /></linearGradient></defs>
          {draw.steps.map((s) => <g key={s.y}><line className="viz-step" x1="0" x2={w} y1={s.y} y2={s.y} /><text x={full} y={s.y + 4} textAnchor="end">{s.t}</text></g>)}
          {!candles && <polygon points={`0,${h - PAD.bottom} ${draw.line} ${w},${h - PAD.bottom}`} fill={`url(#${grad})`} />}
          {draw.avgY != null && f.avg200 && <line className="viz-avg" x1="0" x2={w} y1={draw.avgY} y2={draw.avgY} />}
          {candles ? draw.bars.map((b, i) => { const x = draw.slot * (i + .5), a = draw.Y(Math.max(b.o ?? b.c, b.c)), z = draw.Y(Math.min(b.o ?? b.c, b.c)), bw = Math.max(2, Math.min(9, draw.slot * .62));
            return <g key={b.t} className={`viz-candle ${b.c >= (b.o ?? b.c) ? "up" : "down"}`}><line x1={x} x2={x} y1={draw.Y(b.h ?? b.c)} y2={draw.Y(b.l ?? b.c)} /><rect x={x - bw / 2} width={bw} y={a} height={Math.max(1, z - a)} /></g>; })
            : <polyline className="viz-line" points={draw.line} />}
          <circle className="viz-dot" cx={draw.hiX} cy={draw.Y(f.hi.v)} r="3" />
          <text className="viz-said" x={draw.hiX + (hiSide === "end" ? -9 : 9)} y={draw.Y(f.hi.v) - 6} textAnchor={hiSide}>High {price(f.hi.v, currency)}</text>
          <circle className="viz-dot" cx={draw.loX} cy={draw.Y(f.lo.v)} r="3" />
          <text className="viz-said" x={side(draw.loX) === "end" ? Math.min(w, draw.loX + 4) : side(draw.loX) === "start" ? Math.max(0, draw.loX - 4) : draw.loX} y={draw.Y(f.lo.v) + 18} textAnchor={side(draw.loX)}>Low {price(f.lo.v, currency)}</text>
          {!candles && <circle className={`viz-now${tone ? ` ${tone}` : ""}`} cx={w - 1} cy={draw.ys[draw.ys.length - 1]} r="4" />}
          {draw.months.map((m) => <text key={m.x} x={m.x} y={h - 6} textAnchor="middle">{m.t}</text>)}
          {hit != null && <g className="viz-cross"><line x1={draw.X(hit)} x2={draw.X(hit)} y1={0} y2={h - PAD.bottom} /><circle cx={draw.X(hit)} cy={draw.ys[hit]} r="4" /></g>}
        </svg>
      )}
      {draw && points && hit != null && (
        <div className="viz-tip" style={draw.X(hit) > w / 2 ? { right: full - draw.X(hit) + 10 } : { left: draw.X(hit) + 10 }}>
          <b>{price(points[hit].c, currency)}</b><span>{fmtDate(points[hit].t.slice(0, 10))}</span>
        </div>
      )}
    </div>
  );
}
