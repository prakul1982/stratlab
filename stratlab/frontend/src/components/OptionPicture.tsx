import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { axisInrFor, fmtDate, money } from "../lib/format";
import { exchangeTime } from "../lib/marketHours";
import { IST } from "../lib/format";
import { levelText, optMoney } from "../lib/options";
import { pictureSums, profitZone, SHAPES, structureTitle, structureWords, type Pictured } from "../lib/optionPicture";
import { niceStep } from "../lib/scatter";
import { TYPED } from "../lib/viewState";
import type { OptionStrategy } from "../lib/types";
import type { Figure } from "../lib/viz";
import type { TileGroup } from "./kit";
import { FigureStrip, parseCustom, useSize } from "./viz";
import "./viz/scatter.css";
import "./optionpic.css";

/* The options builder's picture (Release 241): every structure as its own small shape, then what the one picked makes or loses at each level by expiry. Drawn on the
 * index's last kept chain while nothing is priced, and on the real quotes once it is. */

export const OPT_VIEW = { reach: "fit", line: "expiry" };
export const OPT_VIEW_ALLOWED = { reach: ["fit", "5", "10", TYPED], line: ["expiry", "today"] } as const;
export type OptView = typeof OPT_VIEW;
/** The levels drawn: the ones that matter, or so many per cent either side of the price now, a fixed step or one typed under "Custom…" */
const reachOf = (v: string): "fit" | number => { const c = parseCustom(v), n = c?.kind === "number" ? c.n : Number(v); return n > 0 ? Math.min(50, n) : "fit"; };

/** The structures as shapes: one choice, moved by the arrow keys, each with what it is in words. */
export function StructureShapes({ label, groups, value, onChange }: { label: string; groups: TileGroup[]; value: string | null; onChange: (v: string) => void }) {
  const root = useRef<HTMLDivElement>(null);
  const flat = groups.flatMap((g) => g.tiles), stop = flat.some((t) => t.value === value) ? value : flat[0]?.value;
  const key = (e: KeyboardEvent) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step || !flat.length) return;
    e.preventDefault();
    const next = flat[(Math.max(0, flat.findIndex((t) => t.value === stop)) + step + flat.length) % flat.length];
    onChange(next.value);
    window.requestAnimationFrame(() => root.current?.querySelector<HTMLElement>(`[data-v="${CSS.escape(next.value)}"]`)?.focus());
  };
  return (
    <div ref={root} className="opt-shapes" role="radiogroup" aria-label={label} onKeyDown={key}>
      {groups.map((g) => (
        <div key={g.title} className="opt-shape-group" role="group" aria-label={g.title}>
          {g.tiles.map((t) => (
            <button key={t.value} type="button" role="radio" className="opt-shape" aria-checked={t.value === value} data-v={t.value} tabIndex={t.value === stop ? 0 : -1} onClick={() => onChange(t.value)}>
              <svg width="40" height="28" viewBox="0 0 40 28" aria-hidden="true"><path d={SHAPES[t.value] ?? SHAPES.custom} /></svg>
              <b>{t.title}</b>{t.sub && <span className="sub">{t.sub}</span>}
            </button>))}
        </div>))}
    </div>
  );
}

/** What it makes or loses at each level of the underlying, at expiry (and today when asked), with the level now, the break-evens and the usual range marked. */
function PayoffPicture({ p, name, view }: { p: Pictured; name: string; view: OptView }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const f = useMemo(() => pictureSums(p, reachOf(view.reach)), [p, view.reach]);
  const today = view.line === "today" ? f.today : null;
  const d = useMemo(() => {
    if (w < 80 || h < 80) return null;
    const all = [...f.ys, ...(today ?? []), 0], lo = Math.min(...all), hi = Math.max(...all), foot = 26, top = 20, ih = h - foot;
    const X = (v: number) => (v - f.lo) / (f.hi - f.lo) * w, Y = (v: number) => top + (1 - (v - lo) / (hi - lo || 1)) * (ih - top - 8);
    const path = (ys: number[]) => ys.map((y, i) => `${i ? "L" : "M"}${X(f.xs[i]).toFixed(1)},${Y(y).toFixed(1)}`).join("");
    const area = (up: boolean) => `M${X(f.xs[0]).toFixed(1)},${Y(0).toFixed(1)}${f.ys.map((y, i) => `L${X(f.xs[i]).toFixed(1)},${Y(up ? Math.max(0, y) : Math.min(0, y)).toFixed(1)}`).join("")}L${w},${Y(0).toFixed(1)}Z`;
    const step = niceStep(f.hi - f.lo, Math.max(2, Math.max(3, Math.floor(w / 130)))), ticks: number[] = [];
    for (let v = Math.ceil(f.lo / step) * step; v <= f.hi; v += step) if (X(v) > 26 && X(v) < w - 26) ticks.push(Number(v.toPrecision(10)));
    return { X, Y, foot, ih, path, area, ticks };
  }, [f, today, w, h]);
  const move = (e: PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(); setAt(f.lo + Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * (f.hi - f.lo)); };
  const lv = (v: number) => levelText(v, p.tick), axis = axisInrFor(Math.max(...f.ys.map(Math.abs)));
  const near = (v: number, xs: number[]) => xs.reduce((b, x, i) => (Math.abs(x - v) < Math.abs(xs[b] - v) ? i : b), 0);
  const best = f.maxProfit, bx = f.bestAt >= f.lo && f.bestAt <= f.hi ? f.bestAt : null;
  const spot = d ? d.X(p.spot) : 0;
  return (
    <div className="opt-payoff" ref={box} data-testid="opt-picture-payoff">
      {d && (
        <svg width={w} height={h} role="img" onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}
          aria-label={`What it makes or loses at expiry with ${name} from ${lv(f.lo)} to ${lv(f.hi)}. ${name} now ${lv(p.spot)}. ${f.breakevens.length ? `Even at ${f.breakevens.map(lv).join(" and ")}. ` : ""}Most it makes ${best == null ? "has no ceiling" : optMoney(best)}; most it loses ${f.maxLoss == null ? "has no limit" : optMoney(Math.abs(Math.min(0, f.maxLoss)))}.`}>
          {p.move && <rect className="opt-band" x={Math.max(0, d.X(p.spot - p.move))} y={0} width={Math.min(w, d.X(p.spot + p.move)) - Math.max(0, d.X(p.spot - p.move))} height={d.ih} />}
          <path className="opt-up" d={d.area(true)} /><path className="opt-down" d={d.area(false)} />
          <line className="viz-zero" x1={0} x2={w} y1={d.Y(0)} y2={d.Y(0)} />
          {today && <path className="opt-today" d={d.path(today)} />}
          <path className="opt-line" d={d.path(f.ys)} />
          <line className="viz-mark" x1={spot} x2={spot} y1={0} y2={d.ih} />
          <text className="viz-strong" x={spot + (spot > 150 ? -8 : 8)} y={d.ih - 8} textAnchor={spot > 150 ? "end" : "start"}>{name} now {lv(p.spot)}</text>
          {f.breakevens.filter((b) => b >= f.lo && b <= f.hi).map((b, i, all) => { const left = all.length > 1 ? i === 0 : b < p.spot, x = d.X(b), wide = `Even at ${lv(b)}`.length * 6.3 + 8, end = left ? x > wide : x > w - wide; return (
            <g key={b}><circle className="opt-even" cx={x} cy={d.Y(0)} r="5" /><text className="viz-strong" x={x + (end ? -8 : 8)} y={d.Y(0) + (f.at(b - (f.hi - f.lo) / 50) < 0 === end ? -9 : 18)} textAnchor={end ? "end" : "start"}>Even at {lv(b)}</text></g>); })}
          {best != null && best > 0 && bx != null && <text className="viz-strong" x={Math.max(4, Math.min(w - 4, d.X(bx) + 10))} y={Math.max(12, d.Y(best) - 6)} textAnchor={d.X(bx) > w - 190 ? "end" : "start"}>Most you make: {optMoney(best)}</text>}
          {d.ticks.map((t) => <text key={t} x={d.X(t)} y={h - 5} textAnchor="middle">{lv(t)}</text>)}
          {at != null && <g className="viz-cross"><line x1={d.X(at)} x2={d.X(at)} y1={0} y2={d.ih} /><circle cx={d.X(at)} cy={d.Y(f.at(at))} r="4" /></g>}
        </svg>)}
      {d && at != null && (
        <div className="viz-tip" style={d.X(at) > w / 2 ? { right: w - d.X(at) + 10 } : { left: d.X(at) + 10 }}>
          <b>{name} at {lv(at)}</b><span>{((at / p.spot - 1) * 100 >= 0 ? "+" : "−") + Math.abs((at / p.spot - 1) * 100).toFixed(1)}% from now</span>
          <span>At expiry <strong className={f.at(at) < 0 ? "k-down" : "k-up"}>{axis(f.at(at))}</strong></span>
          {f.today && <span>If it moved there today <strong>{axis(f.today[near(at, f.xs)])}</strong></span>}
        </div>)}
    </div>
  );
}

/** The whole first card: the filters' slot, the shapes, the sentence, the picture, its figures and what to do next. */
export function OptionPicture({ s, p, why, waiting, margin, view, shapes, actions }: { s: OptionStrategy; /** the structure priced, or null with `why` in words */ p: Pictured | null; why: string | null; waiting: boolean; margin: number | null;
  view: OptView; shapes: ReactNode; actions: ReactNode }) {
  const f = useMemo(() => (p ? pictureSums(p) : null), [p]);
  const z = p && f ? profitZone(f, p.spot, p.tick) : null;
  const pts = p && f ? Math.abs(f.credit) / (p.lot * p.units) : 0;
  const priced = p && (p.live ? `Priced on the option quotes${p.asOf && Number.isFinite(Date.parse(p.asOf)) ? ` of ${exchangeTime(new Date(p.asOf), IST)}` : ""}` : `Priced on StratLab's recorded chain${p.asOf && Number.isFinite(Date.parse(p.asOf)) ? ` of ${exchangeTime(new Date(p.asOf), IST)}` : ""}`);
  const figures: Figure[] = p && f ? [
    { label: f.credit >= 0 ? "You collect" : "You pay", value: optMoney(Math.abs(f.credit)), note: `${pts < 10 ? pts.toFixed(2) : pts.toFixed(0)} points, ${p.units === 1 ? "one lot" : `${p.units} lots`} of ${p.lot}` },
    { label: "Most you can make", value: f.maxProfit == null ? "No ceiling" : optMoney(f.maxProfit), tone: "up", note: f.maxProfit == null ? "it grows with the move" : z?.inside && f.breakevens.length === 2 ? `at ${levelText(f.bestAt, p.tick)}` : "held to expiry" },
    { label: "Most you can lose", value: f.maxLoss == null ? "No limit" : f.maxLoss >= 0 ? "Nothing" : optMoney(Math.abs(f.maxLoss)), tone: f.maxLoss == null || f.maxLoss < 0 ? "down" : undefined, note: f.maxLoss == null ? "a bought leg further out would cap it" : "held to expiry" },
    { label: "In profit", value: z ? (z.inside ? z.text.replace(/^between (.*) and /, "$1 to ") : z.text) : "Nowhere", note: f.breakevens.length === 2 ? `${((f.breakevens[1] - f.breakevens[0]) / 2 / p.spot * 100).toFixed(1)}% either side of the middle` : f.breakevens.length === 1 ? `${Math.abs((f.breakevens[0] / p.spot - 1) * 100).toFixed(1)}% from now` : undefined },
    ...(p.move ? [{ label: "Usual move by expiry", value: `±${levelText(p.move, p.tick)} points`, note: "from the option prices, two times in three" }] : []),
    { label: "Margin needed", value: margin != null ? money(margin, "INR", 0) : "Not asked yet", note: margin != null ? "the broker's figure" : "the broker's figure, asked when you price it" },
  ] : waiting ? [...["You collect", "Most you can make", "Most you can lose", "In profit"].map((label) => ({ label, value: "–", note: "being read" })),
    { label: "Usual move by expiry", value: "–", note: "from the option prices, two times in three" }, { label: "Margin needed", value: "Not asked yet", note: "the broker's figure, asked when you price it" }] : [];
  const words = p && f ? structureWords(s, p, f) : "";
  return (
    <>
      {shapes}
      <section className="opt-pic">
        <div className="opt-pic-head"><h2 data-testid="opt-picture-title">{structureTitle(s, p)}</h2><p>{words}</p></div>
        <div className="viz-headline">
          <h3>What you make or lose at expiry{p ? `, ${p.units === 1 ? "one lot" : `${p.units} lots`} of ${p.lot}` : ""}</h3>
        </div>
        {p ? <PayoffPicture p={p} name={s.underlying} view={view} /> : <div className="opt-payoff opt-wait" data-testid="opt-picture-wait">
          <svg viewBox="0 0 40 28" preserveAspectRatio="none" aria-hidden="true"><path d={SHAPES[s.structure] ?? SHAPES.custom} vectorEffect="non-scaling-stroke" /></svg>
          <p className="k-note">{waiting ? "Reading the kept chain" : why}</p></div>}
        <p className="k-note" data-testid="opt-picture-source"><b data-testid="opt-same-day">Same-day only: every trade opens and closes on one market day.</b> The picture shows the end at expiry.{p ? ` ${priced}, expiry ${fmtDate(p.expiry, { weekday: true, year: false })}.${p.move ? " Shaded: the usual range by expiry." : ""}${view.line === "today" ? " Dashed: worth now at each level, by StratLab's model." : ""}` : ""}</p>
      </section>
      <FigureStrip figures={figures} label="The structure's figures at expiry" />
      <div className="opt-pic-foot">{actions}</div>
    </>
  );
}
