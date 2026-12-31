import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { axisInrFor, fmtDate, money } from "../lib/format";
import { exchangeTime } from "../lib/marketStamps";
import { IST } from "../lib/format";
import { levelText, optMoney, STRUCTURES } from "../lib/options";
import { BY_LOSS, legsLine, levelList, pictureSums, profitZone, reachedAt, SHAPES, structureTitle, structureWords, viewOf, VIEWS, type Pictured, type ViewId } from "../lib/optionPicture";
import { niceStep } from "../lib/scatter";
import { TYPED } from "../lib/viewState";
import type { OptionStrategy } from "../lib/types";
import { Box, BoxIcon, BoxRow, FigureTiles, Tag, type FigureTile } from "./kit/blocks";
import { parseCustom, useSize } from "./viz";
import "./viz/scatter.css";
import "./optionpic.css";

/* The options builder's picture (Release 241): every structure as its own small shape, then what the one picked makes or loses at each level by expiry. Drawn on the
 * index's last kept chain while nothing is priced, and on the real quotes once it is. */

export const OPT_VIEW = { reach: "fit", line: "expiry" };
export const OPT_VIEW_ALLOWED = { reach: ["fit", "5", "10", TYPED], line: ["expiry", "today"] } as const;
export type OptView = typeof OPT_VIEW;
/** The levels drawn: the ones that matter, or so many per cent either side of the price now, a fixed step or one typed under "Custom…" */
const reachOf = (v: string): "fit" | number => { const c = parseCustom(v), n = c?.kind === "number" ? c.n : Number(v); return n > 0 ? Math.min(50, n) : "fit"; };

/** "It will rise / fall / stay put": pressing one lights the trades of limited loss that fit it. Then the structures as shapes in two groups by the most they can lose: one choice,
 * moved by the arrow keys. */
export function StructurePicks({ name, value, onChange }: { name: string; value: string; onChange: (v: string) => void }) {
  const root = useRef<HTMLDivElement>(null), [said, setSaid] = useState<ViewId | null>(null), view = said ?? viewOf(value), fits: readonly string[] = VIEWS.find((v) => v.id === view)?.fits ?? [];
  const flat = BY_LOSS.flatMap((g) => g.trades.map(([id]) => id)), stop = flat.includes(value) ? value : flat[0];
  const pick = (id: string) => { setSaid(null); onChange(id); };
  const key = (e: KeyboardEvent) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = flat[(flat.indexOf(stop) + step + flat.length) % flat.length];
    pick(next);
    window.requestAnimationFrame(() => root.current?.querySelector<HTMLElement>(`[data-v="${CSS.escape(next)}"]`)?.focus());
  };
  return (
    <Box title={`What do you think ${name} will do?`} note="pick one and the trades that fit light up" testId="opt-view">
      <div className="opt-views" role="group" aria-label={`What ${name} will do`}>
        {VIEWS.map((v) => <BoxRow key={v.id} icon={v.icon} tint={v.tint} on={v.id === view} onOpen={() => setSaid(v.id)} name={<>{v.name}{v.id === view && <span className="sr-only">, picked</span>}</>} actions={v.id === view ? <Tag tint="blue">Picked</Tag> : undefined} testId={`opt-view-${v.id}`}>{v.line}</BoxRow>)}
      </div>
      <div ref={root} className="opt-shapes" role="radiogroup" aria-label="Strategy" onKeyDown={key}>
        {BY_LOSS.map((g) => (
          <div key={g.id} className="opt-shape-group" role="group" aria-label={g.title} data-loss={g.id}>
            <h3><BoxIcon name={g.id === "limited" ? "lock" : "warn"} size={17} />{g.title}</h3>
            <div>
              {g.trades.map(([id, line]) => (
                <button key={id} type="button" role="radio" className="opt-shape" aria-checked={id === value} data-v={id} data-fits={fits.includes(id) ? "" : undefined} tabIndex={id === stop ? 0 : -1} onClick={() => pick(id)}>
                  <svg width="40" height="28" viewBox="0 0 40 28" aria-hidden="true"><path d={SHAPES[id]} /></svg>
                  <b>{id === "custom" ? "Custom legs" : STRUCTURES.find((x) => x.id === id)!.name}</b><span className="sub">{line}</span>
                </button>))}
            </div>
          </div>))}
      </div>
    </Box>
  );
}

/** What it makes or loses at each level of the underlying, at expiry (and today when asked), with the level now, the break-evens and the usual range marked. */
export function PayoffPicture({ p, name, view }: { p: Pictured; name: string; view: OptView }) {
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
  const best = f.maxProfit, bx = f.bestAt >= f.lo && f.bestAt <= f.hi ? f.bestAt : null, worst = f.maxLoss, wx = f.worstAt >= f.lo && f.worstAt <= f.hi ? f.worstAt : null;
  const spot = d ? d.X(p.spot) : 0;
  // the words on the picture never touch each other or the line: the most it can make stands over the line, the price now at the top, the foot or between, the first place with room
  const left = spot > 150, nowW = `${name} now ${lv(p.spot)}`.length * 7, nowX: [number, number] = left ? [spot - 8 - nowW, spot - 8] : [spot + 8, spot + 8 + nowW];
  const bestEnd = d && bx != null && d.X(bx) > w - 190, bestX = d && best != null && best > 0 && bx != null ? Math.max(bestEnd ? 184 : 4, Math.min(w - 4, d.X(bx) + 10)) : null, bestY = d && best != null ? Math.max(12, d.Y(best) - 6) : 0;
  const line = (x: number) => d!.Y(f.at(f.lo + Math.max(0, Math.min(1, x / w)) * (f.hi - f.lo)));
  const room = (y: number) => [0, .25, .5, .75, 1].every((k) => Math.abs(line(nowX[0] + (nowX[1] - nowX[0]) * k) - (y - 4)) > 12)
    && (bestX == null || Math.abs(y - bestY) > 15 || (bestEnd ? bestX < nowX[0] || bestX - 180 > nowX[1] : bestX > nowX[1] || bestX + 180 < nowX[0]))
    && f.breakevens.every((b) => Math.abs(d!.X(b) - (nowX[0] + nowX[1]) / 2) > 150 || Math.abs(d!.Y(0) - y) > 28);
  const nowY = d ? [11, d.ih - 8, 28, d.ih - 26, 46, d.ih - 44].find(room) ?? 11 : 11;
  const loseX = d && wx != null && worst != null && worst < 0 && w > 640 ? (d.X(wx) < w / 2 ? 10 : w - 10) : null;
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
          {/* (the line starts under the words of the most it can make when they stand on it) */}
          <line className="viz-mark" x1={spot} x2={spot} y1={bestX != null && (bestEnd ? spot > bestX - 184 && spot < bestX + 4 : spot > bestX - 4 && spot < bestX + 184) ? bestY + 4 : 0} y2={d.ih} />
          <text className="viz-strong" x={spot + (left ? -8 : 8)} y={nowY} textAnchor={left ? "end" : "start"}>{name} now {lv(p.spot)}</text>
          {f.breakevens.filter((b) => b >= f.lo && b <= f.hi).map((b, i, all) => { const left = all.length > 1 ? i === 0 : b < p.spot, x = d.X(b), said = `${w > 640 || all.length === 1 ? "Ends even at" : "Even"} ${lv(b)}`, wide = said.length * 6.3 + 8, end = left ? x > wide : x > w - wide; return (
            <g key={b}><circle className="opt-even" cx={x} cy={d.Y(0)} r="5" /><text className="viz-strong" x={x + (end ? -8 : 8)} y={d.Y(0) + (f.at(b - (f.hi - f.lo) / 50) < 0 === end ? -9 : 18)} textAnchor={end ? "end" : "start"}>{said}</text></g>); })}
          {bestX != null && <text className="viz-strong" x={bestX} y={bestY} textAnchor={bestEnd ? "end" : "start"}>Most you can make: {optMoney(best!)}</text>}
          {loseX != null && Math.abs(d.Y(f.at(loseX < w / 2 ? f.lo : f.hi)) - d.Y(worst!)) < 2 && (loseX < w / 2 ? nowX[0] > 200 : nowX[1] < w - 200) && <text className="viz-strong" x={loseX} y={d.Y(worst!) - 8} textAnchor={loseX < w / 2 ? "start" : "end"}>Most you can lose: {optMoney(Math.abs(worst!))}</text>}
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

/** The structure picked: its legs in a line, the picture, its figures and what to do next. */
export function OptionPicture({ s, p, why, waiting, margin, view, actions }: { s: OptionStrategy; /** the structure priced, or null with `why` in words */ p: Pictured | null; why: string | null; waiting: boolean; margin: number | null;
  view: OptView; actions: ReactNode }) {
  const f = useMemo(() => (p ? pictureSums(p) : null), [p]);
  const z = p && f ? profitZone(f, p.spot, p.tick) : null;
  const pts = p && f ? Math.abs(f.credit) / (p.lot * p.units) : 0;
  const priced = p && (p.live ? `Priced on the option quotes${p.asOf && Number.isFinite(Date.parse(p.asOf)) ? ` of ${exchangeTime(new Date(p.asOf), IST)}` : ""}` : `Priced on StratLab's recorded chain${p.asOf && Number.isFinite(Date.parse(p.asOf)) ? ` of ${exchangeTime(new Date(p.asOf), IST)}` : ""}`);
  const off = (v: number) => `${Math.abs((v / p!.spot - 1) * 100).toFixed(1)}% ${v >= p!.spot ? "above" : "below"} the price now`;
  const at = (v: number) => { const t = reachedAt(p!, f!, v); return t && (t.startsWith("between") ? `if ${s.underlying} ends ${t}` : `if ${s.underlying} ends at ${t}`); };
  const names = ["Most you can make", "Most you can lose", "Ends even at", "You pay at the start", "Usual move by then", "Margin needed"];
  const tiles: FigureTile[] = p && f ? [
    { label: names[0], value: f.maxProfit == null ? "No ceiling" : optMoney(f.maxProfit), tone: "up", note: f.maxProfit == null ? "it grows with the move" : at(f.maxProfit) || "held to expiry" },
    { label: names[1], value: f.maxLoss == null ? "No limit" : f.maxLoss >= 0 ? "Nothing" : optMoney(Math.abs(f.maxLoss)), tone: f.maxLoss == null || f.maxLoss < 0 ? "down" : undefined, note: f.maxLoss == null ? "a bought leg further out would cap it" : f.maxLoss < 0 ? at(f.maxLoss) || "held to expiry" : "held to expiry" },
    { label: names[2], value: f.breakevens.length ? levelList(f.breakevens.map((b) => levelText(b, p.tick))) : "No price", note: `${f.breakevens.length === 1 ? `${off(f.breakevens[0])}; ` : ""}in profit ${z ? z.text : "nowhere"}` },
    { label: f.credit >= 0 ? "You collect at the start" : names[3], value: optMoney(Math.abs(f.credit)), note: `${pts < 10 ? pts.toFixed(2) : pts.toFixed(0)} points, ${p.units === 1 ? "one lot" : `${p.units} lots`} of ${p.lot}` },
    ...(p.move ? [{ label: names[4], value: `±${levelText(p.move, p.tick)} points`, note: "from the option prices, two times in three" }] : []),
    { label: names[5], value: margin != null ? money(margin, "INR", 0) : "Not asked yet", note: margin != null ? "the broker's figure" : "the broker's figure, asked when you price it" },
  ] : waiting ? names.map((label, i) => ({ label, value: i === 5 ? "Not asked yet" : "–", note: i === 5 ? "the broker's figure, asked when you price it" : i === 4 ? "from the option prices, two times in three" : "being read" })) : [];
  return (
    <Box title={<span data-testid="opt-picture-title">{structureTitle(s, p)}</span>} note={p ? legsLine(p) : undefined} label="What you make or lose at expiry" testId="opt-picture">
      <p className="k-note opt-said">{p && f ? structureWords(s, p, f) : ""}</p>
      {p ? <PayoffPicture p={p} name={s.underlying} view={view} /> : <div className="opt-payoff opt-wait" data-testid="opt-picture-wait">
        <svg viewBox="0 0 40 28" preserveAspectRatio="none" aria-hidden="true"><path d={SHAPES[s.structure] ?? SHAPES.custom} vectorEffect="non-scaling-stroke" /></svg>
        <p className="k-note">{waiting ? "Reading the kept chain" : why}</p></div>}
      <p className="k-note" data-testid="opt-picture-source"><b data-testid="opt-same-day">Same-day only: every trade opens and closes on one market day.</b> The picture shows what you make or lose at expiry.{p ? ` ${priced}, expiry ${fmtDate(p.expiry, { weekday: true, year: false })}.${p.move ? " Shaded: the usual range by expiry." : ""}${view.line === "today" ? " Dashed: worth now at each level, by StratLab's model." : ""}` : ""}</p>
      <FigureTiles tiles={tiles} label="The structure's figures at expiry" cols={3} testId="opt-figures" />
      <div className="opt-pic-foot">{actions}</div>
    </Box>
  );
}
