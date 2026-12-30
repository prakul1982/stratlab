import { useState, type FocusEvent, type PointerEvent as RPointerEvent, type ReactNode } from "react";
import { XYChart } from "../XYChart";
import { ChartTip, Legend, TipRow } from "../parts";
import { linear, textWidth, useWidth } from "../core";
import { niceDomain, plainTick } from "../../../lib/chartFormat";
import { ownerInk } from "../../../lib/companyView";
import { usePhone } from "../../kit";
import type { Block, SceneJSON, Span } from "../../theme/docspec";
import { Spans } from "../../theme/blocks/Spans";
import { TilesBlock } from "../../theme/blocks/TilesBlock";
import {
  CHART_PX, cardsOf, columnsOf, linesOf, type Lines, dotsOf, eventsOf, heightOf, layerBarsOf, matrixOf, moneyOf, multiplesOf, priceOf, scatterOf, scorecardOf,
  axisTicks, moneyUnit, panelCols, shareAsColumns, stacksOf, stepsOf, stripOf, tickText, ticksText, treemapOf, txt, unitWords, waterfallOf, xLabels, type Multiple, type NativeKind, type Score, type Pt,
} from "./model";
import "./charts.css";

/* web203: the engine pages' visuals drawn as web charts from the block's data (model.ts reads it), in the site's colours (CSS variables,
 * so light and dark both hold), at their real width (every SVG's viewBox is its pixels, so its text is the size it says, 11 to 13 px),
 * each with a tooltip on hover or focus giving the exact figure, a named axis or unit, a legend for two or more series, and a "Table" view
 * of the same figures. The line charts are the app's own XYChart. */

export const CAT = (i: number) => `var(--wc-cat-${(i % 8) + 1})`;

type TipRowT = { label: string; value: string; color?: string };
type Tip = { left: number; top: number; heading: string; rows: TipRowT[] } | null;

/** The tooltip of a chart's marks: shown by a pointer over a mark or by keyboard focus on it, placed beside the mark. */
function useTip() {
  const [tip, setTip] = useState<Tip>(null);
  const show = (e: RPointerEvent<Element> | FocusEvent<Element>, heading: string, rows: TipRowT[]) => {
    const el = e.currentTarget as Element;
    const box = el.closest(".wc-plot")?.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    if (!box || !box.width) return;
    setTip({ left: ((r.left + r.width / 2 - box.left) / box.width) * 100, top: Math.max(0, r.top - box.top - 8), heading, rows });
  };
  const hide = () => setTip(null);
  const on = (heading: string, rows: TipRowT[]) => ({
    onPointerEnter: (e: RPointerEvent<Element>) => show(e, heading, rows), onPointerLeave: hide, onFocus: (e: FocusEvent<Element>) => show(e, heading, rows), onBlur: hide,
    tabIndex: 0, role: "img", "aria-label": `${heading}: ${rows.map((x) => `${x.label} ${x.value}`).join(", ")}`,     // rel204 a11y: a named mark is an image (axe aria-prohibited-attr)
  });
  const el = tip ? (
    <ChartTip left={tip.left} top={tip.top} flip={tip.left > 60} heading={tip.heading}>
      {tip.rows.map((x, i) => <TipRow key={i} color={x.color ?? "var(--series-1)"} value={x.value} label={x.label} bar />)}
    </ChartTip>
  ) : null;
  return { on, el };
}

type TableT = { head: string[]; rows: ReactNode[][] };

/** A chart's frame: its unit (what the axis counts), its legend, a "Table" switch to the same figures as a table, and the plot. */
function Frame({ title, kind, unit, legend, table, label, children }: { title?: string; kind: string; unit?: string; legend?: { label: string; color: string; dash?: boolean }[];
  table?: TableT; label: string; children: ReactNode }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <div className="wc" data-chart={kind}>
      {(title || table) && (
        <div className="wc-title">
          {title ? <h3 className="te-block-title">{title}</h3> : <span />}
          {table && <button type="button" className="ch-btn wc-tbtn" aria-pressed={asTable} aria-label={`${asTable ? "Hide" : "Show"} the figures as a table`}
            onClick={() => setAsTable((v) => !v)}>Table</button>}
        </div>
      )}
      {(unit || (legend && legend.length > 1)) && (
        <div className="wc-head">
          {unit && <span className="wc-unit">{unit}</span>}
          {legend && legend.length > 1 && <Legend items={legend.map((l) => ({ ...l, bar: !l.dash }))} />}
        </div>
      )}
      {asTable && table ? (
        <div className="wc-tablewrap" tabIndex={0} role="region" aria-label={`${label}, as a table`}>
          <table className="k-table wc-table" aria-label={label}>
            <thead><tr>{table.head.map((h, i) => <th key={i} className={i ? "num" : undefined}>{h}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => <tr key={i}>{r.map((c, j) => (j ? <td key={j} className="num te-num">{c}</td> : <th key={j} scope="row">{c}</th>))}</tr>)}</tbody>
          </table>
        </div>
      ) : children}
    </div>
  );
}

const Num = ({ p }: { p: Pt }) => <span className="te-num" data-ref={p.ref}>{p.text}</span>;
const ptTable = (pts: Pt[], first: string, second: string): TableT => ({ head: [first, second], rows: pts.map((p) => [p.label, <Num key="v" p={p} />]) });

// ---------- columns (a bar a period) ----------
export function ColumnChart({ pts, highlightLast, height, label, compact }: { pts: Pt[]; highlightLast: boolean; height: number; label: string; compact?: boolean }) {
  const [ref, W] = useWidth<HTMLDivElement>(compact ? 280 : 640, 120);
  const { on, el } = useTip();
  const n = pts.length;
  const PT = 22, PB = 22, PX = 4;
  const vals = pts.map((p) => p.value ?? 0);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const y = linear(lo, hi || 1, height - PB, PT);
  const band = (W - 2 * PX) / Math.max(1, n);
  const bw = Math.min(compact ? 34 : 56, band * 0.64);
  const every = Math.max(1, Math.ceil((textWidth("Mar 2026", CHART_PX.tick) + 6) / band));
  const fits = (s: string) => textWidth(s, CHART_PX.value) <= band - 2;
  return (
    <div className="wc-plot" ref={ref}>
      <svg className="wc-svg" width={W} height={height} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={label}>
        <line x1={PX} x2={W - PX} y1={y(0)} y2={y(0)} className="wc-axisline" />
        {pts.map((p, i) => {
          const cx = PX + band * (i + 0.5), v = p.value ?? 0, top = Math.min(y(v), y(0)), h = Math.max(1, Math.abs(y(v) - y(0)));
          const last = i === n - 1;
          const showV = p.value != null && (fits(p.text) || last) && (!compact || last || fits(p.text));
          return (
            <g key={i} className="wc-mark" {...on(p.label, [{ label: label, value: p.text }])}>
              <rect x={cx - bw / 2} y={top} width={bw} height={h} rx={2} className={highlightLast && !last ? "wc-col soft" : "wc-col"} />
              {showV && <text x={cx} y={v >= 0 ? top - 6 : top + h + 14} textAnchor={last && cx + textWidth(p.text, 12) / 2 > W ? "end" : "middle"}
                className={`wc-val${last && highlightLast ? " strong" : ""}`} data-ref={p.ref}>{p.text}</text>}
              {(i % every === 0 || last) && (last || i + every <= n - 1 || n <= every) &&
                <text x={cx} y={height - 6} textAnchor="middle" className="wc-tick">{p.label}</text>}
            </g>
          );
        })}
      </svg>
      {el}
    </div>
  );
}

// ---------- bars across (a ranking, a share) ----------
export function HBars({ pts, label, color, scaleMax, highlightLast }: { pts: Pt[]; label: string; color?: (i: number) => string; scaleMax?: number; highlightLast?: boolean }) {
  const { on, el } = useTip();
  const max = scaleMax || Math.max(...pts.map((p) => Math.abs(p.value ?? 0)), 0) || 1;
  return (
    <div className="wc-plot wc-hbars" role="list" aria-label={label}>
      {pts.map((p, i) => (
        <div key={i} className="wc-hrow" role="listitem">
          <span className="wc-hlab">{p.label}</span>
          <span className="wc-htrack"><span className={`wc-hbar${highlightLast && i < pts.length - 1 ? " soft" : ""}`} style={{ width: `${(Math.abs(p.value ?? 0) / max) * 100}%`, background: color?.(i) }}
            {...on(p.label, [{ label, value: p.text, color: color?.(i) }])} /></span>
          <span className={`wc-hval${highlightLast && i === pts.length - 1 ? " strong" : ""}`}><Num p={p} /></span>
        </div>
      ))}
      {el}
    </div>
  );
}

// ---------- scatter ----------
function ScatterChart({ block, scene }: { block: Block; scene?: SceneJSON | null }) {
  const s = scatterOf(block, scene);
  const phone = usePhone();
  const H = heightOf("scatter", 0, phone);
  const [ref, W] = useWidth<HTMLDivElement>(640, 240);
  const { on, el } = useTip();
  const PL = 42, PR = 14, PT = 24, PB = 40;
  const xs = s.dots.map((d) => d.x).concat(s.medians ? [s.medians.x] : []), ys = s.dots.map((d) => d.y).concat(s.medians ? [s.medians.y] : []);
  const dx = niceDomain(Math.min(...xs), Math.max(...xs), phone ? 4 : 6), dy = niceDomain(Math.min(...ys), Math.max(...ys), 5);
  const X = linear(dx.min, dx.max, PL, W - PR), Y = linear(dy.min, dy.max, H - PB, PT);
  const colorOf = (g: string) => (s.self ? (g === s.self ? "var(--series-2)" : "var(--series-1)") : CAT(Math.max(0, s.groups.indexOf(g))));
  // the names beside their dots, where they fit without running into one another
  const placed: { l: number; r: number; t: number; b: number }[] = [];
  const labels = s.dots.map((d) => {
    const w = textWidth(d.name, CHART_PX.label), cx = X(d.x), cy = Y(d.y);
    for (const [ax, ay, anchor] of [[cx + 9, cy + 4, "start"], [cx - 9, cy + 4, "end"], [cx, cy - 10, "middle"], [cx, cy + 18, "middle"]] as const) {
      const l = anchor === "start" ? ax : anchor === "end" ? ax - w : ax - w / 2, r = l + w, t = ay - 11, b = ay + 3;
      if (l < 2 || r > W - 2 || t < 2 || b > H - PB + 2) continue;
      if (placed.some((p) => l < p.r && r > p.l && t < p.b && b > p.t)) continue;
      if (s.dots.some((o) => o !== d && X(o.x) > l - 5 && X(o.x) < r + 5 && Y(o.y) > t - 5 && Y(o.y) < b + 5)) continue;
      placed.push({ l, r, t, b });
      return { x: ax, y: ay, anchor };
    }
    return null;
  });
  const fmt = (v: number, u: string) => plainTick(v) + (u === "%" ? "%" : u === "x" ? "x" : "");
  const legend = s.groups.length > 1 ? s.groups.map((g) => ({ label: g || "Companies", color: colorOf(g) })) : undefined;
  const table: TableT = { head: ["Company", s.xLabel || "x", s.yLabel || "y"], rows: s.dots.map((d) => [d.name, <span key="x" className="te-num" data-ref={d.xref}>{d.xt}</span>,
    <span key="y" className="te-num" data-ref={d.yref}>{d.yt}</span>]) };
  return (
    <Frame title={block.title} kind="scatter" legend={legend ? [...legend, ...(s.medians ? [{ label: "Median", color: "var(--muted)", dash: true }] : [])] : undefined} table={table}
      label={block.title || "Scatter"}>
      <div className="wc-plot" ref={ref}>
        <svg className="wc-svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${block.title || "Scatter"}: ${s.yLabel} against ${s.xLabel}`}>
          {dy.ticks.map((t) => <g key={`y${t}`}><line x1={PL} x2={W - PR} y1={Y(t)} y2={Y(t)} className="wc-grid" />
            <text x={PL - 6} y={Y(t) + 4} textAnchor="end" className="wc-tick">{fmt(t, s.yUnit)}</text></g>)}
          {dx.ticks.map((t) => <g key={`x${t}`}><line x1={X(t)} x2={X(t)} y1={PT} y2={H - PB} className="wc-grid" />
            <text x={X(t)} y={H - PB + 15} textAnchor="middle" className="wc-tick">{fmt(t, s.xUnit)}</text></g>)}
          <text x={PL} y={PT - 10} className="wc-axis">{s.yLabel} ↑</text>
          <text x={W - PR} y={H - 6} textAnchor="end" className="wc-axis">{s.xLabel} →</text>
          {s.medians && <g className="wc-median">
            <line x1={X(s.medians.x)} x2={X(s.medians.x)} y1={PT} y2={H - PB} /><line x1={PL} x2={W - PR} y1={Y(s.medians.y)} y2={Y(s.medians.y)} />
          </g>}
          {s.dots.map((d, i) => {
            const me = s.self != null && d.group === s.self;
            return (
              <g key={i} className="wc-mark" {...on(d.name, [{ label: s.xLabel, value: d.xt, color: colorOf(d.group) }, { label: s.yLabel, value: d.yt, color: colorOf(d.group) }])}>
                <circle cx={X(d.x)} cy={Y(d.y)} r={me ? 7 : 5.5} fill={colorOf(d.group)} className="wc-dot" />
                {labels[i] && <text x={labels[i]!.x} y={labels[i]!.y} textAnchor={labels[i]!.anchor} className={`wc-lab${me ? " strong" : ""}`}>{d.name}</text>}
              </g>
            );
          })}
        </svg>
        {el}
      </div>
    </Frame>
  );
}

// ---------- waterfall (bars across, each from where the last ended) ----------
function Waterfall({ block, money }: { block: Block; money?: string }) {
  const phone = usePhone();
  return phone ? <WaterfallAcross block={block} money={money} /> : <WaterfallColumns block={block} money={money} />;
}

const fallClass = (s: { kind: string; value: number }) => (s.kind === "total" ? "total" : s.value >= 0 ? "up" : "down");
const fallLegend = (steps: { kind: string; value: number }[]) => [{ label: "Total", color: "var(--series-1)", on: true },
  { label: "Adds", color: "var(--up)", on: steps.some((x) => x.kind === "delta" && x.value >= 0) },
  { label: "Takes away", color: "var(--down)", on: steps.some((x) => x.kind === "delta" && x.value < 0) }].filter((x) => x.on).map(({ on: _on, ...x }) => x);

/** Words split into lines of at most `w` px at `size` (a column's label under it). */
function wrap(t: string, w: number, size: number): string[] {
  const out: string[] = [];
  for (const word of t.split(" ")) {
    const last = out[out.length - 1];
    if (last && textWidth(`${last} ${word}`, size) <= w) out[out.length - 1] = `${last} ${word}`;
    else out.push(word);
  }
  return out;
}

function WaterfallColumns({ block, money }: { block: Block; money?: string }) {
  const { steps, unit } = waterfallOf(block, money);
  const [ref, W] = useWidth<HTMLDivElement>(900, 300);
  const { on, el } = useTip();
  const n = steps.length, band = W / Math.max(1, n), bw = Math.min(64, band * 0.6);
  const labels = steps.map((s) => wrap(s.name, band - 6, CHART_PX.tick));
  const lines = Math.max(1, ...labels.map((l) => l.length));
  const H = heightOf("waterfall", n, false), PT = 22, PB = 8 + lines * 14;
  const vals = steps.flatMap((s) => [s.from, s.to]);
  const y = linear(Math.min(0, ...vals), Math.max(0, ...vals) || 1, H - PB, PT);
  return (
    <Frame title={block.title} kind="waterfall" unit={unit} label={block.title || "Waterfall"} legend={fallLegend(steps)}
      table={{ head: ["Step", "Figure"], rows: steps.map((s) => [s.name, <span key="v" className="te-num" data-ref={s.ref}>{s.text}</span>]) }}>
      <div className="wc-plot" ref={ref}>
        <svg className="wc-svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={block.title || "Waterfall"}>
          <line x1={0} x2={W} y1={y(0)} y2={y(0)} className="wc-axisline" />
          {steps.map((s, i) => {
            const cx = band * (i + 0.5), top = y(Math.max(s.from, s.to)), h = Math.max(1, Math.abs(y(s.from) - y(s.to))), cls = fallClass(s);
            const next = steps[i + 1];
            return (
              <g key={i} className="wc-mark" {...on(s.name, [{ label: s.kind === "total" ? "Total" : s.value >= 0 ? "Adds" : "Takes away", value: s.text, color: `var(--${cls === "total" ? "series-1" : cls})` }])}>
                <rect x={cx - bw / 2} y={top} width={bw} height={h} rx={2} className={`wc-fcol ${cls}`} />
                {next && <line x1={cx + bw / 2} x2={cx + band - bw / 2} y1={y(s.to)} y2={y(s.to)} className="wc-connector" />}
                <text x={cx} y={top - 6} textAnchor="middle" className={`wc-val${s.kind === "total" ? " strong" : ""}`} data-ref={s.ref}>{s.text}</text>
                {labels[i].map((ln, k) => <text key={k} x={cx} y={H - PB + 16 + k * 14} textAnchor="middle" className="wc-tick">{ln}</text>)}
              </g>
            );
          })}
        </svg>
        {el}
      </div>
    </Frame>
  );
}

function WaterfallAcross({ block, money }: { block: Block; money?: string }) {
  const { steps, unit } = waterfallOf(block, money);
  const { on, el } = useTip();
  const vals = steps.flatMap((s) => [s.from, s.to]);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), span = hi - lo || 1;
  const pc = (v: number) => ((v - lo) / span) * 100;
  return (
    <Frame title={block.title} kind="waterfall" unit={unit} label={block.title || "Waterfall"} legend={fallLegend(steps)}
      table={{ head: ["Step", "Figure"], rows: steps.map((s) => [s.name, <span key="v" className="te-num" data-ref={s.ref}>{s.text}</span>]) }}>
      <div className="wc-plot wc-hbars wc-fall">
        {steps.map((s, i) => {
          const a = Math.min(s.from, s.to), z = Math.max(s.from, s.to);
          const cls = s.kind === "total" ? "total" : s.value >= 0 ? "up" : "down";
          return (
            <div key={i} className={`wc-hrow${s.kind === "total" ? " is-total" : ""}`}>
              <span className="wc-hlab">{s.name}</span>
              <span className="wc-htrack"><span className={`wc-fbar ${cls}`} style={{ left: `${pc(a)}%`, width: `${Math.max(0.6, pc(z) - pc(a))}%` }}
                {...on(s.name, [{ label: s.kind === "total" ? "Total" : s.value >= 0 ? "Adds" : "Takes away", value: s.text, color: `var(--${cls === "total" ? "series-1" : cls})` }])} /></span>
              <span className="wc-hval"><span className="te-num" data-ref={s.ref}>{s.text}</span></span>
            </div>
          );
        })}
        {el}
      </div>
    </Frame>
  );
}

// ---------- stacked bars (who owns the shares; revenue by segment) ----------
function Stacks({ block, money }: { block: Block; money?: string }) {
  const { rows, keys, unit } = stacksOf(block, money);
  const { on, el } = useTip();
  // an owner has one colour on every page (lib/companyView); any other part takes the next of the set
  const color = (k: string) => (block.kind === "ownership_bars" ? ownerInk(k) : CAT(keys.indexOf(k)));
  const single = rows.length === 1;
  const ink = (k: string) => `var(--wc-cat-${(keys.indexOf(k) % 8) + 1}-ink)`;
  // web205 (TCS's "Where the money comes from": the words said "one bar, split by ..." under three separate bars): one whole split into
  // its parts is one bar, each part its colour and figure, with a key that names every part and its figure
  if (single && !rows[0].name) {
    const r = rows[0];
    return (
      <Frame title={block.title} kind="segment_share" unit={unit} label={block.title || "Shares"} table={ptTable(r.parts, "Part", "Figure")}>
        <div className="wc-plot wc-stacks">
          <span className="wc-sbar wc-sbar-one">
            {r.parts.map((p, j) => {
              const w = r.total ? (Math.max(0, p.value ?? 0) / r.total) * 100 : 0;
              return (
                <span key={j} className="wc-seg" style={{ width: `${w}%`, background: color(p.label) }} {...on(p.label, [{ label: p.label, value: p.text, color: color(p.label) }])}>
                  {w >= 14 && <span className="wc-segval" style={{ color: ink(p.label) }}>{p.text}</span>}
                </span>
              );
            })}
          </span>
          <ul className="wc-skey">
            {r.parts.map((p, j) => <li key={j}><span className="wc-sw" style={{ background: color(p.label) }} aria-hidden="true" /><span className="wc-skname">{p.label}</span> <Num p={p} /></li>)}
          </ul>
          {el}
        </div>
      </Frame>
    );
  }
  return (
    <Frame title={block.title} kind={block.kind === "ownership_bars" ? "ownership" : "segment_stack"} unit={unit} label={block.title || "Bars"} legend={keys.map((k) => ({ label: k, color: color(k) }))}
      table={{ head: ["", ...keys], rows: rows.map((r) => [r.name || "Latest", ...keys.map((k) => { const p = r.parts.find((x) => x.label === k); return p ? <Num key={k} p={p} /> : "–"; })]) }}>
      <div className="wc-plot wc-stacks">
        {rows.map((r, i) => (
          <div key={i} className="wc-srow">
            {r.name && <span className="wc-hlab">{r.name}</span>}
            <span className="wc-sbar">
              {r.parts.map((p, j) => {
                const w = r.total ? (Math.max(0, p.value ?? 0) / r.total) * 100 : 0;
                return (
                  <span key={j} className="wc-seg" style={{ width: `${w}%`, background: color(p.label) }} {...on(`${r.name ? `${r.name}: ` : ""}${p.label}`, [{ label: p.label, value: p.text, color: color(p.label) }])}>
                    {w >= 12 && block.kind !== "ownership_bars" && <span className="wc-segval" style={{ color: ink(p.label) }}>{p.text}</span>}
                  </span>
                );
              })}
            </span>
          </div>
        ))}
        {el}
      </div>
    </Frame>
  );
}

// ---------- treemap ----------
function Treemap({ block }: { block: Block }) {
  const phone = usePhone();
  const H = heightOf("treemap", 0, phone);
  const [ref, W] = useWidth<HTMLDivElement>(640, 200);
  const tiles = treemapOf(block, W / H);
  const { on, el } = useTip();
  return (
    <Frame title={block.title} kind="treemap" label={block.title || "Treemap"} legend={undefined} table={ptTable(tiles.map((t) => t.p), "Part", "Share")}>
      <div className="wc-plot wc-tree" ref={ref} style={{ height: H }}>
        {tiles.map((t, k) => {
          const big = t.w * W > 80 && t.h * H > 40;
          return (
            <div key={k} className="wc-tile" style={{ left: `${t.x * 100}%`, top: `${t.y * 100}%`, width: `${t.w * 100}%`, height: `${t.h * 100}%`, background: CAT(t.i), color: `var(--wc-cat-${(t.i % 8) + 1}-ink)` }}
              {...on(t.p.label, [{ label: "Share", value: t.p.text, color: CAT(t.i) }])}>
              {big && <><span className="wc-tname">{t.p.label}</span><span className="wc-tval te-num" data-ref={t.p.ref}>{t.p.text}</span></>}
            </div>
          );
        })}
        {el}
      </div>
    </Frame>
  );
}

// ---------- dots a row (each company's multiple in its part, the part's median marked) ----------
function DotRows({ block }: { block: Block }) {
  const { rows, max, metric } = dotsOf(block);
  const phone = usePhone();
  const [ref, W] = useWidth<HTMLDivElement>(640, 240);
  const { on, el } = useTip();
  const dom = niceDomain(0, max || 1, phone ? 4 : 6, true);
  const PL = 8, PR = 16, ROW = phone ? 46 : 40, TOP = 6;
  const H = TOP + rows.length * ROW + 24;
  const X = linear(0, dom.max, PL, W - PR);
  const unit = rows[0]?.dots[0]?.kind === "x" ? "x" : rows[0]?.dots[0]?.kind === "pct" ? "%" : "";
  return (
    <Frame title={block.title} kind="dots" unit={metric ? `${metric}${unit === "x" ? " (x)" : ""}` : undefined} label={block.title || "Dots"}
      legend={[{ label: "A company", color: "var(--series-1)" }, { label: "The part's median", color: "var(--ink)" }]}
      table={{ head: ["Company", "Part", metric || "Figure"], rows: rows.flatMap((r) => [...r.dots.map((d) => [d.label, r.group, <Num key="v" p={d} />]),
        ...(r.median ? [[`Median, ${r.group}`, r.group, <Num key="m" p={r.median} />]] : [])]) }}>
      <div className="wc-plot" ref={ref}>
        <svg className="wc-svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={block.title || "Dots"}>
          {dom.ticks.map((t) => <g key={t}><line x1={X(t)} x2={X(t)} y1={TOP} y2={H - 22} className="wc-grid" />
            <text x={X(t)} y={H - 6} textAnchor="middle" className="wc-tick">{plainTick(t)}{unit}</text></g>)}
          {rows.map((r, i) => {
            const cy = TOP + i * ROW + ROW - 12;
            return (
              <g key={i}>
                <text x={PL} y={cy - 12} className="wc-lab">{r.group}{r.median ? <tspan className="wc-muted"> · median <tspan data-ref={r.median.ref}>{r.median.text}</tspan></tspan> : null}</text>
                <line x1={PL} x2={W - PR} y1={cy} y2={cy} className="wc-axisline" />
                {r.median?.value != null && <line x1={X(r.median.value)} x2={X(r.median.value)} y1={cy - 8} y2={cy + 8} className="wc-medtick"
                  {...on(`${r.group}: median`, [{ label: metric || "Median", value: r.median.text, color: "var(--ink)" }])} />}
                {r.dots.map((d, j) => d.value == null ? null : (
                  <circle key={j} cx={X(d.value)} cy={cy} r={5.5} className="wc-dot wc-mark" fill="var(--series-1)"
                    {...on(d.label, [{ label: metric || r.group, value: d.text }])} />
                ))}
              </g>
            );
          })}
        </svg>
        {el}
      </div>
    </Frame>
  );
}

// ---------- each part's median with its range ----------
function LayerBars({ block, money }: { block: Block; money?: string }) {
  const { rows, min, max, unit } = layerBarsOf(block, money);
  const { on, el } = useTip();
  const span = max - min || 1, pc = (v: number) => ((v - min) / span) * 100;
  return (
    <Frame title={block.title} kind="layer_bars" unit={unit} label={block.title || "Bars"} legend={[{ label: "Median company", color: "var(--series-1)" }, { label: "Lowest to highest", color: "var(--muted)", dash: true }]}
      table={{ head: ["Part", "Median", "Lowest", "Highest", "Companies"], rows: rows.map((r) => [r.name, <Num key="m" p={r.median} />, r.loT || "–", r.hiT || "–", r.n || "–"]) }}>
      <div className="wc-plot wc-hbars">
        {rows.map((r, i) => {
          const v = r.median.value ?? 0, a = Math.min(v, 0), z = Math.max(v, 0);
          return (
            <div key={i} className="wc-hrow">
              <span className="wc-hlab">{r.name}{r.n ? <span className="wc-muted"> ({r.n})</span> : null}</span>
              <span className="wc-htrack">
                {min < 0 && max > 0 && <span className="wc-zeromark" style={{ left: `${pc(0)}%` }} aria-hidden="true" />}
                {r.lo != null && r.hi != null && <span className="wc-range" style={{ left: `${pc(r.lo)}%`, width: `${Math.max(0.5, pc(r.hi) - pc(r.lo))}%` }} />}
                <span className="wc-fbar total" style={{ left: `${pc(a)}%`, width: `${Math.max(0.6, pc(z) - pc(a))}%` }}
                  {...on(r.name, [{ label: "Median", value: r.median.text }, ...(r.loT ? [{ label: "Lowest", value: r.loT, color: "var(--muted)" }] : []), ...(r.hiT ? [{ label: "Highest", value: r.hiT, color: "var(--muted)" }] : [])])} />
              </span>
              <span className="wc-hval"><Num p={r.median} /></span>
            </div>
          );
        })}
        {el}
      </div>
    </Frame>
  );
}

// ---------- a check a row against the family ----------
function Strip({ block, money: page }: { block: Block; money?: string }) {
  const money = moneyUnit(block, page);
  const rows = stripOf(block);
  const [ref, W] = useWidth<HTMLDivElement>(640, 240);
  const { on, el } = useTip();
  const ROW = 62, H = rows.length * ROW + 4, PL = 6, PR = 14;
  // feat207cmp: a row's marks keep the words the server gave them (a company's own history: "Its own median"); a check's are the family's
  const w = rows[0] ?? { value: { label: "The company" }, median: { label: "Family median" }, p10: { label: "Family's tenth" }, p90: { label: "Family's ninetieth" } };
  const own = w.median.label !== "Family median";
  const band = own ? `${w.p10.label} to ${w.p90.label.replace(/^Its own /, "")}` : "Family's tenth to ninetieth";
  return (
    <Frame title={block.title} kind="flag_strip" label={block.title || "Checks"} legend={[{ label: w.value.label, color: "var(--series-1)" }, { label: own ? "Outside its own band" : "Beyond the family's tenth", color: "var(--orange)" }, { label: w.median.label, color: "var(--ink)" }, { label: band, color: "color-mix(in srgb, var(--series-1) 28%, var(--card))" }]}
      table={{ head: [own ? "Company" : "Check", w.value.label, w.median.label, own ? "Tenth percentile" : "Tenth", own ? "Ninetieth percentile" : "Ninetieth"], rows: rows.map((r) => [r.name, <Num key="a" p={r.value} />, <Num key="b" p={r.median} />, r.p10.text || "–", r.p90.text || "–"]) }}>
      <div className="wc-plot" ref={ref}>
        <svg className="wc-svg" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={block.title || "Checks"}>
          {rows.map((r, i) => {
            // deep206web: each row on a round axis of its own (2 or 3 ticks, from zero where zero is near), drawn as a light track with its
            // ticks, so the family's band is as long as its spread, not the whole row
            const X = linear(r.lo, r.hi, PL, W - PR), cy = i * ROW + 30;
            return (
              <g key={i}>
                <text x={PL} y={cy - 14} className="wc-lab">{r.name} <tspan className="wc-muted">· <tspan data-ref={r.value.ref}>{r.value.text}</tspan></tspan></text>
                <line x1={PL} x2={W - PR} y1={cy} y2={cy} className="wc-track" />
                {r.ticks.map((t, k) => (
                  <g key={t}>
                    <line x1={X(t)} x2={X(t)} y1={cy - 7} y2={cy + 7} className={t === 0 ? "wc-zero" : "wc-grid"} />
                    <text x={X(t)} y={cy + 21} textAnchor={X(t) - PL < 14 ? "start" : W - PR - X(t) < 14 ? "end" : "middle"} className="wc-tick">{ticksText(r.ticks, r.kind, money)[k]}</text>
                  </g>
                ))}
                {r.p10.value != null && r.p90.value != null && <rect x={X(r.p10.value)} y={cy - 5} width={Math.max(2, X(r.p90.value) - X(r.p10.value))} height={10} rx={3} className="wc-band" />}
                {r.median.value != null && <line x1={X(r.median.value)} x2={X(r.median.value)} y1={cy - 8} y2={cy + 8} className="wc-medtick" />}
                <circle cx={X(r.value.value!)} cy={cy} r={6} fill={r.ci != null ? CAT(r.ci) : r.out ? "var(--orange)" : "var(--series-1)"} className="wc-dot wc-mark"
                  {...on(r.name, [{ label: r.value.label, value: r.value.text }, { label: r.median.label, value: r.median.text, color: "var(--ink)" },
                    { label: band, value: `${r.p10.text} to ${r.p90.text}`, color: "var(--muted)" }])} />
              </g>
            );
          })}
        </svg>
        {el}
      </div>
    </Frame>
  );
}

// ---------- compact tables: the scorecard, who sells what ----------
function Scorecard({ block }: { block: Block }) {
  const s = scorecardOf(block);
  if (s.heat) return <HeatGrid block={block} s={s} />;
  return (
    <div className="wc" data-chart="scorecard">
      <div className="wc-tablewrap" tabIndex={0} role="region" aria-label={block.title || "Scorecard"}>
        <table className="k-table wc-score" aria-label={block.title || "Scorecard"}>
          <thead><tr><th scope="col"><span className="sr-only">Row</span></th>{s.cols.map((c) => <th key={c.id} scope="col" className="num">{c.label}</th>)}</tr></thead>
          <tbody>{s.rows.map((r, i) => (
            <tr key={i}><th scope="row">{r.name}</th>{r.cells.map((c, j) => (
              <td key={j} className={`num${r.best[j] ? " wc-best" : ""}`}>{c.text ? <Num p={c} /> : "–"}{r.best[j] && <span className="sr-only"> (the better of the two)</span>}</td>
            ))}</tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}

/* web205 (owner: "the header row has no labels", "the caption promises 'the darker the cell, the higher', but no shading is shown",
 * "narrow in a wide card"): a grid of figures as a heatmap: the corner names the rows' axis and a header over the columns names theirs;
 * each cell is shaded in one hue by where its figure sits between the grid's lowest and highest (the site's blue mixed into the card, so
 * light and dark both hold and the cell's text keeps its contrast); a key under it gives the lightest and darkest cells' figures. */
function HeatGrid({ block, s }: { block: Block; s: Score }) {
  const h = s.heat!;
  const shade = (t: number) => `color-mix(in srgb, var(--series-1) ${Math.round(10 + Math.max(0, t) * 52)}%, var(--card))`;
  const grid = h.mode === "grid";
  const lower = s.cols.filter((c) => c.better === "lower").map((c) => c.label);
  const phone = usePhone();
  // web205 (the cement theme's parts side by side at 390: one column showing, the rest scrolled out of sight): on a phone a grid of more
  // than three columns is a card a row, each measure and its shaded figure two to a line
  // (30 Dec 2026: three measures named in words are as wide: the peers' table was cut at its second. Only a grid under short heads (a rate, a year) keeps three)
  const wordy = s.cols.some((c) => c.label.length > 10), cards = phone && s.cols.length > (grid && !wordy ? 3 : 2);
  return (
    <div className="wc wc-heat" data-chart="heatmap" data-mode={h.mode}>
      {cards ? (
        <ul className="wc-heatcards" aria-label={block.title || "Grid"}>
          {s.rows.map((r, i) => (
            <li key={i} className="wc-heatcard">
              <span className="wc-heatcard-name">{r.name}</span>
              <dl>{r.cells.map((c, j) => (
                <div key={j} className="wc-heatcell" data-heat={h.share[i][j] < 0 ? undefined : h.share[i][j].toFixed(2)} style={h.share[i][j] < 0 ? undefined : { background: shade(h.share[i][j]) }}>
                  <dt>{s.cols[j].label}</dt><dd>{c.text ? <Num p={c} /> : "–"}</dd>
                </div>
              ))}</dl>
            </li>
          ))}
        </ul>
      ) : <div className="wc-tablewrap" tabIndex={0} role="region" aria-label={block.title || "Grid"}>
        <table className={`k-table wc-score wc-heatgrid${grid ? " is-grid" : ""}`} aria-label={block.title || "Grid"} style={grid ? { maxWidth: `${200 + s.cols.length * 150}px` } : undefined}>
          <thead>
            {grid && h.colAxis ? (
              <>
                <tr>
                  <th scope="col" rowSpan={2} className="wc-corner">{h.rowAxis || <span className="sr-only">Row</span>}</th>
                  <th scope="colgroup" colSpan={s.cols.length} className="wc-colaxis">{h.colAxis}</th>
                </tr>
                <tr>{s.cols.map((c) => <th key={c.id} scope="col" className="num">{c.label}</th>)}</tr>
              </>
            ) : (
              <tr><th scope="col" className="wc-corner">{h.rowAxis || <span className="sr-only">Row</span>}</th>{s.cols.map((c) => <th key={c.id} scope="col" className="num">{c.label}</th>)}</tr>
            )}
          </thead>
          <tbody>{s.rows.map((r, i) => (
            <tr key={i}><th scope="row" className={grid ? "num" : undefined}>{r.name}</th>{r.cells.map((c, j) => (
              <td key={j} className="num wc-heatcell" data-heat={h.share[i][j] < 0 ? undefined : h.share[i][j].toFixed(2)}
                style={h.share[i][j] < 0 ? undefined : { background: shade(h.share[i][j]) }}>{c.text ? <Num p={c} /> : "–"}</td>
            ))}</tr>
          ))}</tbody>
        </table>
      </div>}
      <div className="wc-heatkey" aria-label="Shading key">
        {/* feat207cmp: a shading of levels only (companies side by side: never which is better) says lower and higher */}
        {grid ? <span className="te-num" data-ref={h.lo.ref}>{h.lo.text}</span> : <span>{h.level ? "Lower" : "Weaker"}</span>}
        <span className="wc-heatramp" style={{ background: `linear-gradient(90deg, ${shade(0)}, ${shade(1)})` }} aria-hidden="true" />
        {grid ? <span className="te-num" data-ref={h.hi.ref}>{h.hi.text}</span> : <span>{h.level ? "Higher" : "Stronger"}</span>}
        <span className="wc-muted">{grid ? "lighter is lower, darker is higher" : h.level ? "each column on its own, darker where the figure is higher; it says where a figure stands, not which is better"
          : `each column on its own, darker where the figure is better${lower.length ? ` (lower is better for ${lower.join(" and ")})` : ""}`}</span>
      </div>
    </div>
  );
}

function Matrix({ block }: { block: Block }) {
  const m = matrixOf(block);
  return (
    <div className="wc" data-chart="matrix">
      <div className="wc-tablewrap" tabIndex={0} role="region" aria-label={block.title || "Matrix"}>
        <table className="k-table wc-score" aria-label={block.title || "Who sells what"}>
          <thead><tr><th scope="col">Company</th>{m.cols.map((c) => <th key={c.id} scope="col" className="num">{c.name}</th>)}</tr></thead>
          <tbody>{m.rows.map((r, i) => (
            <tr key={i}><th scope="row">{r.name}</th>{m.cols.map((c) => (
              <td key={c.id} className="num">{r.marks[c.id] === "own" ? <span className="wc-mk" title="From its own reported segments">●<span className="sr-only">Yes, from its segments</span></span>
                : r.marks[c.id] ? <span className="wc-mk part" title="From the part it is counted in">○<span className="sr-only">Yes, from its part</span></span> : ""}</td>
            ))}</tr>
          ))}</tbody>
        </table>
      </div>
      <p className="k-note">● from the company's own reported segments; ○ from the part it is counted in.</p>
    </div>
  );
}

// ---------- words in order: a chain's parts, how the deck is made, the parts' lanes ----------
function Steps({ block }: { block: Block }) {
  const steps = stepsOf(block);
  const sizes = steps.map((s) => s.size?.value ?? 0), max = Math.max(0, ...sizes) || 1;
  return (
    <ol className="wc wc-steps" data-chart={block.kind} aria-label={block.title || "Steps"}>
      {steps.map((s, i) => (
        <li key={i} className="wc-step">
          <span className="wc-stepn" aria-hidden="true">{i + 1}</span>
          <span className="wc-stepname">{s.name}</span>
          {s.text && <span className="wc-steptext">{s.text}</span>}
          {s.extra && s.extra.length > 0 && <span className="wc-steptext wc-muted">{s.extra.join(", ")}</span>}
          {s.size && s.size.text && <span className="wc-stepsize"><span className="wc-stepbar" style={{ width: `${((s.size.value ?? 0) / max) * 100}%` }} /><Num p={s.size} /></span>}
          {s.sub && <span className="wc-stepsub te-num">{s.sub}</span>}
        </li>
      ))}
    </ol>
  );
}

/** A sentence that wraps keeps each amount on one line: "₹58,534 cr" never ends a line at its number. */
const wholeAmounts = (t: string) => t.replace(/(\d) (lakh cr|lakh|cr|bn|mn|tn|billion|million)\b/g, (_, d: string, u: string) => `${d}\u00a0${u.replace(" ", "\u00a0")}`);

function Money({ block }: { block: Block }) {
  const { parties, flows } = moneyOf(block);
  return (
    <div className="wc" data-chart="money_flow">
      <ul className="wc-flows" aria-label={block.title || "Who pays whom"}>
        {flows.map((f, i) => (
          <li key={i} className="wc-flow">
            <span className="wc-party">{f.from}</span>
            <span className="wc-arrow" aria-hidden="true"><span className="te-num" data-ref={f.ref}>{wholeAmounts(f.text)}</span></span>
            <span className="sr-only"> pays {f.text} to </span>
            <span className="wc-party">{f.to}</span>
          </li>
        ))}
      </ul>
      {parties.some((p) => p.text) && <dl className="wc-parties">{parties.filter((p) => p.text).map((p, i) => <div key={i}><dt>{p.title}</dt><dd>{p.text}</dd></div>)}</dl>}
    </div>
  );
}

function Cards({ block, region }: { block: Block; region?: string }) {
  const { items, cols } = cardsOf(block);
  // deep206web (HDFCBANK's four findings: three and one alone): on a desktop the cards take as many columns (3, else 2, else 4) as leave
  // no card alone on the last line
  const phone = usePhone();
  const n = items.length;
  const across = n <= 3 ? n : [3, 2, 4].find((k) => n % k !== 1) ?? 3;
  return (
    <ul className={`wc wc-cards${cols <= 1 ? " one" : ""}`} data-chart="icons" aria-label={block.title || "Findings"}
      style={!phone && cols > 1 && n > 1 ? { gridTemplateColumns: `repeat(${across}, minmax(0, 1fr))` } : undefined}>
      {items.map((it, i) => (
        <li key={i} className="wc-card">
          {it.badge && <span className="wc-badge">{it.badge}</span>}
          {it.title && <span className="wc-cardtitle">{it.title}</span>}
          <span className="wc-cardtext">{Array.isArray(it.text) ? <Spans spans={it.text as Span[]} region={region} /> : txt(it.text)}</span>
          {it.sub && <span className="wc-cardsub">{it.sub}</span>}
        </li>
      ))}
    </ul>
  );
}

function Events({ block }: { block: Block }) {
  const ev = eventsOf(block);
  return (
    <ol className="wc wc-events" data-chart="event_line" aria-label={block.title || "Dated events"}>
      {ev.map((e, i) => (
        <li key={i} className="wc-event">
          <span className="wc-edate te-num" data-ref={e.dateRef}>{e.date}</span>
          <span className="wc-ename">{e.name}</span>
          {e.what && <span className="wc-ewhat">{e.what}</span>}
        </li>
      ))}
    </ol>
  );
}

// ---------- small multiples: a panel a measure ----------
/* web205 (owner, the live HDFCBANK page: "a tiny 5-bar chart in the left quarter of a full-width card", "the x labels of adjacent panels
 * run into each other", "no y-axis or gridlines", "the dashed line is the family median, but no median is drawn"): one measure takes the
 * block's whole width; two or more share the row evenly (panelCols); each panel has light gridlines with two or three ticks in its unit,
 * a zero line where it counts from zero (a negative change below it), its latest value labelled, the family median dashed where the server
 * sent it, and x labels that stay inside the panel (xLabels). */
export function Panel({ g, height, label, full }: { g: Multiple; height: number; label: string; full?: boolean }) {
  const [ref, W] = useWidth<HTMLDivElement>(full ? 640 : 280, 120);
  const { on, el } = useTip();
  const cols = g.mode === "columns";
  const vals = [...g.pts.map((p) => p.value), ...g.med.map((m) => m?.value ?? null)].filter((v): v is number => v != null);
  // a line keeps a little air above and below (a point never sits on the frame's edge)
  // (more below than above: a trough's label sits under its point)
  const vlo = Math.min(...vals), vhi = Math.max(...vals), air = cols ? 0 : (vhi - vlo) * 0.08;
  const d = axisTicks(vlo - air, vhi, cols);
  const ticks = d.ticks;
  const said = ticksText(ticks, g.kind, g.money), tw = Math.max(...said.map((t) => textWidth(t, CHART_PX.tick)), 16);
  const PL = tw + 6, PR = 4, PT = 20, PB = 26;
  const y = linear(d.min, d.max, height - PB, PT);
  const n = g.pts.length, band = (W - PL - PR) / Math.max(1, n);
  // columns sit in bands; a line's points run edge to edge, inset by half their end labels so each label centres under its point
  const w0 = textWidth(g.pts[0]?.label ?? "", CHART_PX.tick) / 2 + 2, w1 = Math.max(textWidth(g.pts[n - 1]?.label ?? "", CHART_PX.tick) / 2, textWidth(g.pts[n - 1]?.text ?? "", CHART_PX.strong) / 2) + 2;
  const cx = (i: number) => (cols || n < 2 ? PL + band * (i + 0.5) : PL + w0 + ((W - PR - w1 - PL - w0) * i) / (n - 1));
  const bw = Math.min(full ? 48 : 28, band * 0.62);
  const xl = xLabels(g.pts.map((_, i) => cx(i)), g.pts.map((p) => textWidth(p.label, CHART_PX.tick)), PL, W - PR);
  const zero = d.min <= 0 && d.max >= 0 ? y(0) : null;
  const medPath = g.med.map((m, i) => (m?.value == null ? null : `${cx(i)},${y(m.value)}`));
  const segs: string[][] = [];
  medPath.forEach((p, i) => { if (!p) return; if (i === 0 || !medPath[i - 1]) segs.push([]); segs[segs.length - 1].push(p); });
  // deep206web (the cement theme's quarters: "a break in the line is a quarter not every one of them reports", and the line ran straight
  // across the gap): a period without a figure breaks the line
  const lines: string[] = [];
  g.pts.forEach((p, i) => { if (p.value == null) return; if (i === 0 || g.pts[i - 1].value == null) lines.push(""); lines[lines.length - 1] += `${cx(i)},${y(p.value)} `; });
  const fits = (s: string) => textWidth(s, CHART_PX.value) <= band - 4;
  const lastI = n - 1;
  // which figures are printed, and where (a figure's box never overlaps another's): the latest, the first where it has room, then on a line
  // of six points or more its highest and its lowest (deep206web, web205's leftover: "a 10-year line labels only its first and last"), then
  // on a full-width panel every figure that fits its band
  const place = (i: number) => {
    const p = g.pts[i], v = p.value as number, last = i === lastI;
    const base = zero ?? y(d.min);
    const top = Math.min(y(v), base), h = Math.max(1, Math.abs(y(v) - base));
    const below = cols && v < 0;
    const prev = g.pts[i - 1]?.value, next = g.pts[i + 1]?.value;
    const trough = !cols && (prev != null || next != null) && (prev == null || v < prev) && (next == null || v < next);
    const under = trough && y(v) + 21 <= height - PB + 2;
    const vy = cols ? (below ? (top + h + 16 <= height - PB + 2 ? top + h + 13 : top - 6) : top - 6) : under ? y(v) + 17 : y(v) - 9;
    const w = textWidth(p.text, last ? CHART_PX.strong : CHART_PX.value);
    const anchor: "end" | "start" | "middle" = last && cx(i) + w / 2 > W ? "end" : i === 0 && cx(i) - w / 2 < PL ? "start" : "middle";
    const x = anchor === "end" ? W - PR : anchor === "start" ? PL : cx(i);
    const x0 = anchor === "end" ? x - w : anchor === "start" ? x : x - w / 2;
    // (RELIANCE's first growth figure, wider than its column, ran under the next, taller bar: a column's figure that reaches over its
    // neighbour's bar is lifted clear of it)
    let ly = vy;
    for (const k of [i - 1, i + 1]) {
      const o = g.pts[k]?.value;
      if (!cols || o == null || k < 0 || k >= n || vy > base) continue;
      const left = cx(k) - bw / 2, right = cx(k) + bw / 2, topK = Math.min(y(o), base);
      if (x0 + w > left && x0 < right && ly + 3 > topK) ly = Math.max(12, topK - 6);
    }
    return { i, x, y: ly, anchor, box: [x0 - 3, ly - 12, x0 + w + 3, ly + 3] as const };
  };
  const hasV = (i: number) => i >= 0 && i < n && g.pts[i].value != null;
  const order: number[] = [lastI];
  if (hasV(0) && textWidth(g.pts[0].text, CHART_PX.value) <= band * 2 - 4) order.push(0);
  const valued = g.pts.map((_, i) => i).filter(hasV);
  if (!cols && valued.length >= 6) {
    const hiI = valued.reduce((a, b) => ((g.pts[b].value as number) > (g.pts[a].value as number) ? b : a));
    const loI = valued.reduce((a, b) => ((g.pts[b].value as number) < (g.pts[a].value as number) ? b : a));
    order.push(hiI, loI);
  }
  if (full) valued.forEach((i) => { if (fits(g.pts[i].text)) order.push(i); });
  const shown = new Map<number, ReturnType<typeof place>>();
  const extreme = new Set(order.slice(order.indexOf(lastI) + 1).filter((i) => i !== 0));
  for (const i of order) {
    if (shown.has(i) || !hasV(i)) continue;
    // (a high or low that reads the same as a figure already printed says nothing new: "4.7x" twice side by side)
    if (extreme.has(i) && !full && [...shown.keys()].some((k) => g.pts[k].text === g.pts[i].text)) continue;
    const q = place(i);
    const clash = [...shown.values()].some((o) => q.box[0] < o.box[2] && o.box[0] < q.box[2] && q.box[1] < o.box[3] && o.box[1] < q.box[3]);
    if (!clash || i === lastI) shown.set(i, q);
  }
  return (
    <div className="wc-plot" ref={ref}>
      <svg className="wc-svg" width={W} height={height} viewBox={`0 0 ${W} ${height}`} role="img" aria-label={label}>
        {ticks.map((t, k) => (
          <g key={t}>
            <line x1={PL} x2={W - PR} y1={y(t)} y2={y(t)} className="wc-grid" />
            <text x={PL - 6} y={y(t) + 4} textAnchor="end" className="wc-tick">{said[k]}</text>
          </g>
        ))}
        {zero != null && <line x1={PL} x2={W - PR} y1={zero} y2={zero} className="wc-zero" />}
        {!cols && lines.map((l, k) => <polyline key={k} points={l.trim()} className="wc-line" />)}
        {g.pts.map((p, i) => {
          if (p.value == null) return null;
          const v = p.value, last = i === lastI;
          const med = g.med[i];
          const tip = on(p.label, [{ label: g.name, value: p.text }, ...(med ? [{ label: "Family median", value: med.text, color: "var(--muted)" }] : [])]);
          const base = zero ?? y(d.min);
          const top = Math.min(y(v), base), h = Math.max(1, Math.abs(y(v) - base));
          const lab = shown.get(i);
          return (
            <g key={i} className="wc-mark" {...tip}>
              {cols ? <rect x={cx(i) - bw / 2} y={top} width={bw} height={h} rx={2} className={last ? "wc-col" : "wc-col soft"} />
                : <circle cx={cx(i)} cy={y(v)} r={last ? 4.5 : 3} className={last ? "wc-pt last" : "wc-pt"} />}
              {lab && <text x={lab.x} y={lab.y} textAnchor={lab.anchor} className={`wc-val${last ? " strong" : ""}`} data-ref={p.ref}>{p.text}</text>}
            </g>
          );
        })}
        {/* the family median over the marks, so a column never hides it */}
        {segs.map((s, i) => (s.length > 1 ? <polyline key={i} points={s.join(" ")} className="wc-medline" /> :
          <line key={i} x1={Number(s[0].split(",")[0]) - band * 0.4} x2={Number(s[0].split(",")[0]) + band * 0.4} y1={Number(s[0].split(",")[1])} y2={Number(s[0].split(",")[1])} className="wc-medline" />))}
        {xl.map((l) => <text key={l.i} x={l.x} y={height - 6} textAnchor="start" className="wc-tick wc-xtick">{g.pts[l.i].label}</text>)}
      </svg>
      {el}
    </div>
  );
}

function Multiples({ block, money }: { block: Block; money?: string }) {
  const { groups, unit, median, shared } = multiplesOf(block, money);
  const phone = usePhone();
  const [ref, W] = useWidth<HTMLDivElement>(960, 200);
  const labels = [...new Set(groups.flatMap((g) => g.pts.map((p) => p.label)))];
  const one = groups.length === 1;
  const cols = panelCols(groups.length, W);
  // the words over the panels say only what is drawn: "each on its own scale" with two panels or more on their own scales
  const head = one || shared ? unit || undefined : unit ? `${unit}, each on its own scale` : "Each on its own scale";
  const legend = median ? [{ label: one ? groups[0].name : "The company", color: "var(--series-1)" }, { label: "Family median", color: "var(--muted)", dash: true }] : undefined;
  const table: TableT = { head: ["", ...labels], rows: groups.flatMap((g) => [[g.name, ...labels.map((l) => { const p = g.pts.find((x) => x.label === l); return p ? <Num key={l} p={p} /> : "–"; })],
    ...(g.med.some(Boolean) ? [[`${g.name}: family median`, ...labels.map((l) => { const i = g.pts.findIndex((x) => x.label === l); const m = i >= 0 ? g.med[i] : null; return m ? <Num key={l} p={m} /> : "–"; })]] : [])]) };
  return (
    <Frame title={block.title} kind="small_multiples" unit={head} legend={legend} label={block.title || "Small multiples"} table={table}>
      <div className="wc-multi" ref={ref} data-cols={cols} style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
        {groups.map((g, i) => (
          <div key={i} className="wc-multi-one">
            {!one && <span className="wc-multi-name">{g.name}{!unit && g.unit ? <span className="wc-multi-unit">, {g.unit}</span> : null}</span>}
            <Panel g={g} full={one} height={one ? heightOf("columns", 0, phone) : heightOf("multiple", 0, phone)} label={`${g.name}: ${block.title || ""}`} />
          </div>
        ))}
      </div>
    </Frame>
  );
}

// ---------- lines (the app's own chart) ----------
/* web205 (the cement theme's "EBITDA margin together, year by year": a line whose top point sat over the top tick, ticks without their
 * unit, its Table switch floating mid-right on a row of its own): a line over periods is a full-width panel, its title beside its Table
 * switch, ticks in its unit bracketing the data, its latest point labelled. */
/* feat207cmp: a line a series over the same periods (a comparison's companies, one measure, one scale): the app's own chart, a colour and a
 * legend entry a company, a gap where a company has no figure for a period (its block's note says which), each point's tooltip the server's
 * own text, and a Table of the same figures. */
function Lines({ block, l }: { block: Block; l: Lines }) {
  const phone = usePhone();
  const series = l.series.map((x, i) => {
    const text = (v: number) => x.pts.find((p) => p?.value === v)?.text ?? tickText(v, l.kind, l.money);
    return { label: x.name, values: x.pts.map((p) => p?.value ?? null), color: CAT(x.ci ?? i), format: text };
  });
  const table: TableT = { head: ["", ...l.labels], rows: l.series.map((x) => [x.name, ...x.pts.map((p, j) => (p ? <Num key={j} p={p} /> : "–"))]) };
  return (
    <Frame title={block.title} kind="lines" unit={l.unit || undefined} label={block.title || "Lines"} table={table}>
      <div className="wc-plot">
        <XYChart series={series} axisLabels={l.labels} labels={l.labels} format={(v) => tickText(v, l.kind, l.money)} axisFormat={(v) => tickText(v, l.kind, l.money)}
          height={heightOf("line", l.labels.length, phone)} ariaLabel={block.title || "Lines"} ranges={false} zoom={false} table={false} legend />
      </div>
    </Frame>
  );
}

function Line({ block, money }: { block: Block; money?: string }) {
  const many = linesOf(block, money);
  if (many) return <Lines block={block} l={many} />;
  const { pts, unit } = columnsOf(block, money);
  const phone = usePhone();
  const kind = pts.find((p) => p.kind)?.kind ?? "";
  const g: Multiple = { name: block.title || "Value", pts, med: pts.map(() => null), kind, mode: "line", unit, money: moneyUnit(block, money) };
  return (
    <Frame title={block.title} kind="line" unit={g.unit || undefined} label={block.title || "Line"} table={ptTable(pts, "Period", "Figure")}>
      <Panel g={g} full height={heightOf("columns", 0, phone)} label={block.title || "Line"} />
    </Frame>
  );
}

function Price({ block, money: page }: { block: Block; money?: string }) {
  const p = priceOf(block);
  const money = moneyUnit(block, page);
  const phone = usePhone();
  const marks = [...new Map(p.markers.map((m) => [m.name, m])).values()];
  const hasIndex = p.index.some((v) => v != null);
  const n = p.values.length;
  // the band (tenth to ninetieth) as a shaded area under a flat line at its top, its median a dashed reference line, the index a grey line
  const series = [
    ...(p.band ? [{ label: "Tenth to ninetieth percentile", values: p.values.map(() => p.band!.hi.value), color: "transparent", width: 0,
      area: { base: p.band.lo.value as number, pos: "var(--series-1)" }, inTooltip: false, inLegend: false }] : []),
    { label: p.name, values: p.values, breaks: p.breaks, color: "var(--series-1)" },
    ...(hasIndex ? [{ label: p.indexName || "Index", values: p.index, color: "var(--muted)", width: 1.5 }] : []),
  ];
  const fmt = (v: number) => { const i = p.values.indexOf(v); return i >= 0 && p.texts[i] ? p.texts[i] : tickText(v, p.kind === "price" && !money.startsWith("$") ? "" : p.kind, money); };
  // deep206web (web205's leftover: the line's "Table" switch sat alone on a row of its own over the chart): the title and the Table switch
  // share the frame's head row, as every other chart's do; the table lists the drawn points
  const when = (t: string) => (/^\d{4}-\d{2}-\d{2}/.test(t) ? new Date(`${t.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : t);
  // (the server's figures only: the index is drawn rebased for the eye, not printed)
  const table: TableT = { head: ["Date", p.name || "Figure"], rows: p.times.map((t, i) => [when(t), p.texts[i] || "–"]) };
  return (
    <Frame title={block.title} kind="price" label={block.title || "Price"} table={table}>
      <div className="wc-head"><span className="wc-unit">{p.kind === "price" ? unitWords("price", money) : unitWords(p.kind, money)}</span>
        {marks.length > 0 && <span className="wc-muted wc-small">{marks.map((m) => `${m.key}: ${m.name}`).join(" · ")}</span>}
        {p.band && <span className="wc-muted wc-small">Shaded: <span className="te-num" data-ref={p.band.lo.ref}>{p.band.lo.text}</span> to <span className="te-num" data-ref={p.band.hi.ref}>{p.band.hi.text}</span>{p.band.median ? <>; dashed: median <span className="te-num" data-ref={p.band.median.ref}>{p.band.median.text}</span></> : null}</span>}</div>
      <XYChart series={series} x={p.at ?? undefined} times={p.times} format={fmt} axisFormat={p.kind === "price" && money.startsWith("₹") ? undefined : (v) => tickText(v, p.kind, money)} height={heightOf("line", n, phone)} ariaLabel={block.title || "Price"} ranges={false} zoom={false}
        legend={hasIndex} include={p.band ? [p.band.lo.value, p.band.hi.value] : undefined}
        refs={p.band?.median?.value != null ? [{ v: p.band.median.value, dash: true, color: "var(--muted)" }] : []}
        xMarkers={p.markers.map((m) => ({ x: p.at?.[m.i] ?? m.i, label: m.key, dash: true }))} table={false} />
    </Frame>
  );
}

/** The kinds whose frame carries the block's title beside its "Table" switch (the figure's own head row). */
export const FRAMED = new Set(["price_events", "time_line", "scatter", "small_multiples", "waterfall", "segment_mix", "ownership_bars", "treemap", "valuation_dots", "layer_bars", "flag_strip", "share_bars", "seasonality"]);

/** The web chart for a visual block of a covered kind (model.nativeKind). */
export function WebChart({ kind, block, scene, region, money }: { kind: NativeKind; block: Block; scene?: SceneJSON | null; region?: string; money?: string }) {
  const phone = usePhone();
  switch (kind) {
    case "kpi_tiles": return <div className="wc" data-chart="tiles"><TilesBlock block={block} /></div>;
    case "icons": return <Cards block={block} region={region} />;
    case "value_chain": case "nodes": case "lanes": return <Steps block={block} />;
    case "money_flow": return <Money block={block} />;
    case "scatter": return <ScatterChart block={block} scene={scene} />;
    case "small_multiples": return <Multiples block={block} money={money} />;
    case "time_line": return <Line block={block} money={money} />;
    case "price_events": return <Price block={block} money={money} />;
    case "waterfall": return <Waterfall block={block} money={money} />;
    case "segment_mix": case "ownership_bars": return <Stacks block={block} money={money} />;
    case "treemap": return <Treemap block={block} />;
    case "valuation_dots": return <DotRows block={block} />;
    case "layer_bars": return <LayerBars block={block} money={money} />;
    case "event_line": return <Events block={block} />;
    case "scorecard": return <Scorecard block={block} />;
    case "matrix": return <Matrix block={block} />;
    case "flag_strip": return <Strip block={block} money={money} />;
    case "share_bars": case "seasonality": {
      const c = columnsOf(block, money);
      // a bar a period, oldest at the top as the server's words say, the latest highlighted; a ranking, bars across as given
      if (kind === "share_bars")
        return <Frame title={block.title} kind="bars" unit={c.unit} label={block.title || "Bars"} table={ptTable(c.pts, shareAsColumns(block) ? "Period" : "Item", "Figure")}>
          <HBars pts={c.pts} label={block.title || "Bars"} highlightLast={shareAsColumns(block) && c.pts.length > 1}
            color={c.pts.some((p) => p.ci != null) ? (i) => CAT(c.pts[i].ci ?? i) : c.pts.some((p) => p.own) ? (i) => (c.pts[i].own ? "var(--series-2)" : "var(--series-1)") : undefined} /></Frame>;
      return (
        <Frame title={block.title} kind="columns" unit={c.unit} label={block.title || "Columns"} table={ptTable(c.pts, kind === "seasonality" ? "Quarter" : "Period", "Figure")}>
          <ColumnChart pts={c.pts} highlightLast={c.highlightLast} height={heightOf("columns", c.pts.length, phone)} label={block.title || "Columns"} />
        </Frame>
      );
    }
  }
}
