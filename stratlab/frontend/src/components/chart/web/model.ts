/* web203 (owner, 21 Dec: "make it a proper visual, not a photo"): the engine pages' visuals as web charts drawn from the block's own data
 * (the DocSpec block's meta: its points, bars, steps and cells), never the PDF scene's picture. This file only reads what the server sent
 * into plain chart models (every printed figure is the cell's display string with its model id, as everywhere on the page); the drawing is
 * in WebCharts.tsx. Positions are worked out here (a bar's length, a running total's top), but no figure is formatted or printed of our own:
 * the one exception is a numeric axis's tick (as every chart in the app draws them), which names its unit.
 *
 * Sizing (owner: "proper sizing is needed"): chart text is CHART_PX (11 to 13 px, never scaled with the width: every SVG here is drawn at
 * its real width, viewBox = its pixels), and each chart's height suits its content (heightOf). */
import { cellRef, cellText, type Block, type SceneJSON } from "../../theme/docspec";

/** The chart text sizes, in CSS px (the page's chart text: 11 to 13). */
export const CHART_PX = { tick: 11, label: 12, value: 12, strong: 13 } as const;

/** The visual kinds drawn as web charts. A kind not here falls back to the server's scene, drawn in the site's colours at its own size. */
export const NATIVE_KINDS = [
  "kpi_tiles", "icons", "value_chain", "nodes", "lanes", "money_flow", "scatter", "small_multiples", "share_bars", "layer_bars", "time_line",
  "waterfall", "segment_mix", "treemap", "ownership_bars", "seasonality", "valuation_dots", "event_line", "price_events", "scorecard",
  "matrix", "flag_strip",
] as const;
export type NativeKind = (typeof NATIVE_KINDS)[number];
const NATIVE = new Set<string>(NATIVE_KINDS);

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);
const list = (x: unknown): Record<string, unknown>[] => (Array.isArray(x) ? x.filter(isObj) : []);
const meta = (b: Block) => (isObj(b.meta) ? b.meta : {});

/** A cell's number (its "value"), or a bare number; null when it has none. */
export function num(c: unknown): number | null {
  if (typeof c === "number") return Number.isFinite(c) ? c : null;
  if (isObj(c) && typeof c.value === "number" && Number.isFinite(c.value)) return c.value;
  return null;
}
/** A cell's printed text, or "" when it has none (never the dash a table prints for a gap). */
export const txt = (c: unknown): string => (c == null ? "" : Array.isArray(c) && c.length === 0 ? "" : cellText(c));
const ref = (c: unknown) => cellRef(c);
/** The cell's kind ("pct", "amt", "x", "price", "count", "chg", "date"). */
export const kindOf = (c: unknown): string => (isObj(c) && typeof c.kind === "string" ? c.kind : "");

/** One printed figure of a chart: what it is (a year, a company), its number for drawing, the server's text and model id. */
export type Pt = { label: string; value: number | null; text: string; ref?: string; kind?: string;
  /** feat207cmp: the company's colour index (its place in a comparison), the same on every chart of the page */
  ci?: number;
  /** ov252: the company the page is about, marked among its peers */
  own?: boolean };

/** Points of a list of {label|name, value, cell}: the number is the cell's (else the item's), the text the cell's. */
export function pointsOf(items: unknown): Pt[] {
  return list(items).map((it) => {
    const c = it.cell ?? it.value;
    return { label: txt(it.label ?? it.name), value: num(it.cell) ?? num(it.value), text: txt(c), ref: ref(c), kind: kindOf(c),
      ...(typeof it.ci === "number" ? { ci: it.ci } : {}), ...(it.own ? { own: true } : {}) };
  }).filter((p) => p.label || p.text);
}

/** rel225 (every US full analysis and theme said "₹ crore" over "$331.8 bn"): the money unit a block's figures are counted in, by the currency
 *  their own printed text carries, else the page's (the DocSpec header's unit, or its market's: DocSpecView). A block never says another
 *  currency than its figures do. */
export function moneyUnit(b: Block, money?: string): string {
  const said = JSON.stringify(meta(b));
  const [usd, inr] = [said.includes("$"), said.includes("₹")];
  // ov252 (NetEase files in yuan): an amount printed "CNY 112.6 bn" counts its axis in the same money
  const other = /"−?([A-Z]{3}) \d[\d.,]*(?: (?:m|bn|tn))?"/.exec(said)?.[1];
  if (other) return `${other} million`;
  if (usd && !inr) return money?.startsWith("$") ? money : "$ million";
  if (inr && !usd) return money?.startsWith("₹") ? money : "₹ crore";
  return money ?? "₹ crore";
}
/** The money a market's pages count in. */
export const MARKET_MONEY: Record<string, string | undefined> = { US: "$ million", IN: "₹ crore" };
const isUsd = (money: string) => money.startsWith("$");
/** The sign of money counted in m, bn and tn: "$" of "$ million", "CNY " of "CNY million"; "" for rupees (counted in crore). */
const signOf = (money: string) => isUsd(money) ? "$" : /^[A-Z]{3} million$/.test(money) ? money.slice(0, 4) : "";

/** The words that name a unit on an axis, from the cells' kind and the money the figures are in. */
export function unitWords(kind: string | undefined, money = "₹ crore"): string {
  switch (kind) {
    case "pct": return "%";
    case "chg": return "% change";
    case "x": return "times (x)";
    case "amt": return isUsd(money) ? "US dollars" : signOf(money).trim() || money;
    case "price": return isUsd(money) ? "$ a share" : money.startsWith("₹") ? "₹ a share" : `${money.split(" ")[0]} a share`;
    case "count": return "number";
    default: return "";
  }
}

/** Whether a block is drawn as a web chart (its kind is covered and it has the data to draw). */
export function nativeKind(b: Block): NativeKind | null {
  if (!NATIVE.has(b.kind)) return null;
  const m = meta(b);
  const has: Record<string, () => boolean> = {
    kpi_tiles: () => list(m.tiles).length > 0 || (b.rows ?? []).length > 0,
    icons: () => list(m.items).length > 0,
    value_chain: () => list(m.stages).length > 0,
    nodes: () => list(m.parts).length > 0,
    lanes: () => list(m.lanes).length > 0,
    money_flow: () => list(m.items).length > 0,
    scatter: () => list(m.points).some((p) => typeof p.x === "number" && typeof p.y === "number"),
    small_multiples: () => list(m.groups).some((g) => list(g.points).length > 0),
    share_bars: () => pointsOf(m.items).some((p) => p.value != null),
    layer_bars: () => list(m.layers).length > 0,
    time_line: () => pointsOf(m.points).some((p) => p.value != null) || list(m.series).some((x) => pointsOf(x.points).some((p) => p.value != null)),
    waterfall: () => list(m.steps).length >= 2,
    segment_mix: () => pointsOf(m.items).length > 0 || list(m.groups).length > 0,
    treemap: () => pointsOf(m.items).some((p) => (p.value ?? 0) > 0),
    ownership_bars: () => list(m.bars).length > 0,
    seasonality: () => pointsOf(m.quarters).length > 0,
    valuation_dots: () => list(m.dots).length > 0,
    event_line: () => list(m.items).length > 0,
    price_events: () => list(m.line).length > 1,
    scorecard: () => list(m.rows).length > 0 && list(m.cols).length > 0,
    matrix: () => list(m.rows).length > 0 && list(m.cols).length > 0,
    flag_strip: () => list(m.groups).length > 0,
  };
  return has[b.kind]?.() ? (b.kind as NativeKind) : null;
}

/** Where each bar across starts and how wide it is, in per cent of its track: from the left with no figure below zero, else from one zero line, a figure
 *  below zero to its left (a peer's margin of −39.8% was a bar to the right, longer than the +24.5% above it). */
export function barsAcross(values: number[], scaleMax?: number): { left: number; width: number }[] {
  const below = Math.max(0, ...values.map((v) => -v)), above = Math.max(scaleMax || 0, ...values, 0), span = below + above || 1;
  return values.map((v) => ({ left: ((v < 0 ? below + v : below) / span) * 100, width: (Math.abs(v) / span) * 100 }));
}

// ---------- the models ----------
export type Columns = { pts: Pt[]; highlightLast: boolean; unit: string };
/** Columns a period each (sales by year, a quarter's share): the latest highlighted when the order is time's. */
export function columnsOf(b: Block, money?: string): Columns {
  const m = meta(b);
  const pts = pointsOf(b.kind === "seasonality" ? m.quarters : b.kind === "time_line" ? m.points : m.items);
  return { pts, highlightLast: b.kind !== "seasonality" && pts.length > 1, unit: unitWords(pts.find((p) => p.kind)?.kind, moneyUnit(b, money)) };
}

/** feat207cmp: a line a series over the same periods (a comparison's companies, one measure): the periods in the order the server gave
 *  (meta.labels), each series' point in each period or null where it has none (a gap in its line, said in the block's note). Null when the
 *  block is a single line (meta.points). */
export type Lines = { money: string; labels: string[]; series: { name: string; pts: (Pt | null)[]; ci?: number }[]; kind: string; unit: string };
export function linesOf(b: Block, money?: string): Lines | null {
  const m = meta(b);
  const ss = list(m.series);
  if (!ss.length) return null;
  const given = Array.isArray(m.labels) ? m.labels.map((x) => txt(x)).filter(Boolean) : [];
  const labels = given.length ? given : [...new Set(ss.flatMap((x) => pointsOf(x.points).map((p) => p.label)))];
  const series = ss.map((x) => {
    const pts = pointsOf(x.points);
    return { name: txt(x.name) || txt(x.key), pts: labels.map((l) => pts.find((p) => p.label === l) ?? null), ...(typeof x.ci === "number" ? { ci: x.ci } : {}) };
  }).filter((x) => x.pts.some((p) => p?.value != null));
  const kind = series.flatMap((x) => x.pts).find((p) => p?.kind)?.kind ?? "";
  return { labels, series, kind, money: moneyUnit(b, money), unit: unitWords(kind, moneyUnit(b, money)) };
}

/** share_bars: a bar a period in time's order (keep_order) draws as columns; a ranking draws as bars across. */
export const shareAsColumns = (b: Block) => meta(b).keep_order === true;

/** A panel of small multiples: its points, the family median in each of its periods where the server sent one (the dashed line; a period
 *  with none is a gap), and how it is drawn: a ratio or a multiple (a level) as a line with its points, an amount or a change as columns
 *  from zero (web205: a change below zero is a column below the zero line). */
export type Multiple = { name: string; pts: Pt[]; med: (Pt | null)[]; kind: string; mode: "line" | "columns"; unit: string;
  /** rel225: the money the panel counts in ("$ million", "₹ crore"), for its ticks */
  money?: string };
const atOf = (r?: string) => (r && r.includes("@") ? r.slice(r.lastIndexOf("@") + 1) : "");
export function multiplesOf(b: Block, money?: string): { groups: Multiple[]; shared: boolean; unit: string; median: boolean } {
  const m = meta(b);
  const groups = list(m.groups).map((g) => {
    const pts = pointsOf(g.points);
    const kind = pts.find((p) => p.kind)?.kind ?? "";
    // web205 (owner: "the dashed line is the family median, but no median is drawn"): the median of each period, matched to its point by
    // the period its model id names ("kpi:cet1:median@Sep 2025" beside "kpi:cet1@Sep 2025"), else in order when one a point; else the
    // family's latest median across the panel (the one figure the server sent)
    const line = Array.isArray(g.median_line) ? g.median_line : [];
    const byAt = new Map(line.map((c) => [atOf(ref(c)), c] as const).filter(([k]) => k));
    const one = (c: unknown, label: string): Pt | null => (num(c) == null ? null : { label, value: num(c), text: txt(c), ref: ref(c), kind: kindOf(c) });
    let med: (Pt | null)[] = pts.map((p) => (byAt.has(atOf(p.ref)) ? one(byAt.get(atOf(p.ref)), "Family median") : null));
    if (!med.some(Boolean) && line.length === pts.length) med = line.map((c) => one(c, "Family median"));
    if (!med.some(Boolean) && g.median != null && num(g.median) != null) med = pts.map(() => one(g.median, "Family median"));
    const mode: Multiple["mode"] = kind === "pct" || kind === "x" ? "line" : "columns";
    return { name: txt(g.name) || txt(g.key), pts, med, kind, mode, unit: unitWords(kind, moneyUnit(b, money)), money: moneyUnit(b, money) };
  }).filter((g) => g.pts.length > 0);
  // one unit over the panels only when every panel counts in it (revenue in ₹ crore beside its growth in % is said panel by panel)
  const units = new Set(groups.map((g) => g.unit));
  return { groups, shared: m.shared === true, unit: units.size === 1 ? [...units][0] : "", median: groups.some((g) => g.med.some(Boolean)) };
}

/** web205: how many panels of small multiples sit side by side in a row `width` px wide: as many as fit at `min` px each, then evened out
 *  so the rows hold the same number (five panels in a row of four are three and two... never four and one): 2 → halves, 3 → thirds. */
export function panelCols(n: number, width: number, min = 240, gap = 24): number {
  if (n <= 1) return 1;
  const fit = Math.max(1, Math.min(n, Math.floor((width + gap) / (min + gap))));
  const rows = Math.ceil(n / fit);
  return Math.ceil(n / rows);
}

/** web205: the x labels of a panel that are printed, each centred under its point but kept inside the panel (the first and the last
 *  pushed in from the edges, so neighbouring panels' labels never touch): the first and the last always, and between them every k-th that
 *  keeps `gap` px clear of the ones kept. `centres` are the points' x, `widths` their labels' widths. Returns each label's left edge. */
export function xLabels(centres: number[], widths: number[], left: number, right: number, gap = 8): { i: number; x: number }[] {
  const n = centres.length;
  if (!n) return [];
  const box = (i: number) => { const a = Math.min(Math.max(left, centres[i] - widths[i] / 2), Math.max(left, right - widths[i])); return { i, a, z: a + widths[i] }; };
  if (n === 1) return [{ i: 0, x: box(0).a }];
  const first = box(0), last = box(n - 1);
  if (first.z + gap > last.a) return [{ i: n - 1, x: last.a }];      // no room for both: the latest alone
  const kept = [first];
  const step = Math.max(1, Math.ceil((Math.max(...widths) + gap) / Math.max(1, (right - left) / n)));
  for (let i = step; i < n - 1; i += step) {
    const b = box(i);
    if (b.a >= kept[kept.length - 1].z + gap && b.z + gap <= last.a) kept.push(b);
  }
  kept.push(last);
  return kept.map(({ i, a }) => ({ i, x: a }));
}

/** web205 (owner: "light gridlines with 2–3 ticks"): a panel's axis: its domain the data with a little air (from zero when the panel counts
 *  from zero, a negative change below it), and two or three round ticks inside it. */
export function axisTicks(lo: number, hi: number, zero: boolean): { min: number; max: number; ticks: number[] } {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) { lo = 0; hi = 1; }
  if (hi === lo) { const d = Math.abs(hi) * 0.1 || 1; hi += d; lo -= zero && lo === 0 ? 0 : d; }
  const air = (Math.max(hi, zero ? 0 : hi) - Math.min(lo, zero ? 0 : lo)) * 0.06;
  const min = zero ? (lo < 0 ? lo - air : 0) : lo - air;
  const max = zero && hi <= 0 ? 0 : hi + air;
  const span = max - min;
  const steps: number[] = [];
  for (let e = Math.floor(Math.log10(span / 4)) - 1; e <= Math.ceil(Math.log10(span)) + 1; e++) for (const k of [1, 2, 2.5, 5]) steps.push(k * 10 ** e);
  const inside = (st: number) => { const t: number[] = []; for (let v = Math.ceil(min / st - 1e-9) * st; v <= max + 1e-9; v += st) t.push(Math.round(v / st) * st); return t; };
  const best = steps.map(inside).find((t) => t.length >= 2 && t.length <= 3) ?? inside(steps.find((st) => inside(st).length <= 3) ?? span);
  return { min, max, ticks: best.map((v) => (Math.abs(v) < 1e-9 ? 0 : v)) };
}

/** web205: an axis tick in the unit the panel counts (12%, +4%, 1.9x, 95,000): three at most. rel225: a dollar axis is written as the page's
 *  dollar figures are ("$100 bn", from $ million), and a thousand is grouped as the currency's readers group it. */
export function tickText(v: number, kind: string, money = "₹ crore", more = 0): string {
  const to = (x: number, dp: number) => Math.round(x * 10 ** dp) / 10 ** dp;
  const r = to(v, (Math.abs(v) >= 100 ? 0 : 1) + more);
  const plain = Math.abs(r) >= 1000 ? Math.abs(r).toLocaleString(money.startsWith("₹") ? "en-IN" : "en-US") : String(Math.abs(r));
  if (signOf(money) && (kind === "amt" || kind === "price")) {
    const a = Math.abs(v), short = (x: number) => String(to(x, 1 + more));
    const amount = kind === "price" || a === 0 ? plain : a >= 1e6 ? `${short(a / 1e6)} tn` : a >= 1000 ? `${short(a / 1000)} bn` : `${plain} m`;
    return `${v < 0 ? "\u2212" : ""}${signOf(money)}${amount}`;
  }
  const sign = r < 0 ? "\u2212" : kind === "chg" && r > 0 ? "+" : "";
  return `${sign}${plain}${kind === "pct" || kind === "chg" ? "%" : kind === "x" ? "x" : ""}`;
}

/** An axis's own ticks in words, each different from the next: a narrow span is written to one more decimal ("1.55%, 1.6%, 1.65%", never 1.6% twice). */
export function ticksText(ticks: number[], kind: string, money?: string): string[] {
  const at = (more: number) => ticks.map((t) => tickText(t, kind, money, more)), apart = (t: string[]) => new Set(t).size === new Set(ticks).size;
  return [0, 1, 2].map(at).find(apart) ?? at(3);
}

export type Dot = { name: string; x: number; y: number; xt: string; yt: string; xref?: string; yref?: string; group: string; size: number | null };
export type Scatter = { dots: Dot[]; groups: string[]; self: string | null; xLabel: string; yLabel: string; xUnit: string; yUnit: string;
  medians: { x: number; y: number } | null };
/** A scatter: a dot a company, its group's colour; the company of a company page (its own group beside "Peers") is the one marked; the
 *  medians are the server's (the scene's meta), drawn as dashed lines. */
export function scatterOf(b: Block, scene?: SceneJSON | null): Scatter {
  const m = meta(b);
  const dots: Dot[] = list(m.points).filter((p) => typeof p.x === "number" && typeof p.y === "number").map((p) => {
    const c = isObj(p.cells) ? p.cells : {};
    return { name: txt(p.name) || String(p.key ?? p.symbol ?? ""), x: p.x as number, y: p.y as number, xt: txt(c.x), yt: txt(c.y), xref: ref(c.x), yref: ref(c.y),
      group: txt(p.group), size: num(p.size) };
  });
  const groups = [...new Set(dots.map((d) => d.group))];
  const self = groups.includes("Peers") ? groups.find((g) => g && g !== "Peers") ?? null : null;
  const md = isObj(scene?.meta) && isObj(scene?.meta?.medians) ? (scene!.meta!.medians as Record<string, unknown>) : null;
  const medians = md && typeof md.x === "number" && typeof md.y === "number" ? { x: md.x, y: md.y } : null;
  const first = list(m.points).find((p) => isObj(p.cells));
  const cx = first && isObj(first.cells) ? (first.cells as Record<string, unknown>) : {};
  const unitOf = (k: string) => k === "pct" || k === "chg" ? "%" : k === "x" ? "x" : "";
  return { dots, groups, self, xLabel: txt(m.x_label), yLabel: txt(m.y_label), xUnit: unitOf(kindOf(cx.x)), yUnit: unitOf(kindOf(cx.y)), medians };
}

export type Step = { name: string; kind: "total" | "delta"; value: number; text: string; ref?: string; from: number; to: number };
/** A waterfall's steps with where each bar starts and ends: a total stands on zero, a step moves the running total by its value. */
export function waterfallOf(b: Block, money?: string): { steps: Step[]; unit: string } {
  let run = 0;
  const raw = list(meta(b).steps);
  const steps = raw.map((s) => {
    const v = num(s.value) ?? num(s.cell) ?? 0;
    const kind = s.kind === "total" ? "total" : "delta";
    const from = kind === "total" ? 0 : run;
    const to = kind === "total" ? v : run + v;
    run = to;
    return { name: txt(s.name), kind, value: v, text: txt(s.cell), ref: ref(s.cell), from, to } as Step;
  });
  const k = raw.map((s) => kindOf(s.cell)).find(Boolean);
  return { steps, unit: typeof meta(b).unit === "string" && meta(b).unit ? String(meta(b).unit) === "%" ? "% of revenue" : String(meta(b).unit) : unitWords(k, moneyUnit(b, money)) };
}

export type StackRow = { name: string; parts: Pt[]; total: number };
/** Bars split into parts (who owns the shares a quarter; revenue by segment a period): each part's width is its share of the bar's parts. */
export function stacksOf(b: Block, money?: string): { rows: StackRow[]; keys: string[]; unit: string } {
  const m = meta(b);
  const src = b.kind === "ownership_bars" ? list(m.bars).map((r) => ({ name: txt(r.name), parts: pointsOf(r.parts) }))
    : list(m.groups).length ? list(m.groups).map((g) => ({ name: txt(g.name), parts: pointsOf(g.items) }))
      : [{ name: "", parts: pointsOf(m.items) }];
  // a bar of shares (each part a % of the whole) is drawn against the whole, 100, when its parts are not all of it (a quarter whose filing
  // states only the promoters' holding is a bar 39% long, never a full bar)
  const rows = src.map((r) => {
    const sum = r.parts.reduce((s, p) => s + Math.max(0, p.value ?? 0), 0);
    const shares = r.parts.length > 0 && r.parts.every((p) => p.kind === "pct") && sum <= 100.5;
    return { ...r, total: shares ? 100 : sum };
  }).filter((r) => r.parts.length);
  const keys: string[] = [];
  for (const r of rows) for (const p of r.parts) if (!keys.includes(p.label)) keys.push(p.label);
  return { rows, keys, unit: unitWords(rows.flatMap((r) => r.parts).find((p) => p.kind)?.kind, moneyUnit(b, money)) };
}

export type DotRow = { group: string; dots: Pt[]; median: Pt | null };
export function dotsOf(b: Block): { rows: DotRow[]; max: number; metric: string } {
  const m = meta(b);
  const meds = isObj(m.medians) ? m.medians : {};
  const rows: DotRow[] = [];
  for (const d of list(m.dots)) {
    const g = txt(d.group);
    let r = rows.find((x) => x.group === g);
    if (!r) { const mc = meds[g]; r = { group: g, dots: [], median: mc ? { label: "Median", value: num(mc), text: txt(mc), ref: ref(mc) } : null }; rows.push(r); }
    r.dots.push({ label: txt(d.name), value: num(d.x) ?? num(d.cell), text: txt(d.cell), ref: ref(d.cell), kind: kindOf(d.cell) });
  }
  const max = Math.max(0, ...rows.flatMap((r) => [...r.dots.map((d) => d.value ?? 0), r.median?.value ?? 0]));
  return { rows, max, metric: txt(m.metric) };
}

export type LayerBar = { name: string; median: Pt; lo: number | null; hi: number | null; loT: string; hiT: string; n: string };
export function layerBarsOf(b: Block, money?: string): { rows: LayerBar[]; min: number; max: number; unit: string } {
  const rows = list(meta(b).layers).map((l) => {
    const c = isObj(l.cells) ? l.cells : {};
    return { name: txt(l.name), median: { label: "Median", value: num(c.median) ?? num(l.median), text: txt(c.median), ref: ref(c.median), kind: kindOf(c.median) },
      lo: num(c.lo) ?? num(l.lo), hi: num(c.hi) ?? num(l.hi), loT: txt(c.lo), hiT: txt(c.hi), n: txt(c.n) };
  });
  const vals = rows.flatMap((r) => [r.median.value, r.lo, r.hi]).filter((v): v is number => v != null);
  return { rows, min: Math.min(0, ...vals), max: Math.max(0, ...vals), unit: unitWords(rows.find((r) => r.median.kind)?.median.kind, moneyUnit(b, money)) };
}

export type Score = { cols: { id: string; label: string; better: string }[]; rows: { name: string; cells: Pt[]; best: boolean[] }[];
  /** web205: a grid shaded by its values (the price's assumptions: "the darker the cell, the higher ..."), with its two axes named */
  heat: null | { rowAxis: string; colAxis: string; lo: Pt; hi: Pt;
    /** "grid": one scale over every cell (one measure, as the price's growth needed); "columns": each column ordered on its own, darker the
     *  better by the column's own direction (the theme's parts side by side, a measure a column) */
    mode: "grid" | "columns"; share: number[][];
    /** feat207cmp: the shading orders levels only (meta.scale "level": companies side by side), never better or worse */
    level?: boolean } };
const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
/** A scorecard (the company beside its peers' median; a grid of the price's assumptions): a compact table; where a column says which way
 *  is better and has two figures, the better one is marked (the shading only orders the cells of a column). */
export function scorecardOf(b: Block): Score {
  const m = meta(b);
  const cols = list(m.cols).map((c) => ({ id: String(c.id ?? ""), label: txt(c.label), better: String(c.better ?? "") }));
  const rows = list(m.rows).map((r) => {
    const cells = isObj(r.cells) ? r.cells : {};
    return { name: txt(r.name), cells: cols.map((c) => ({ label: c.label, value: num(cells[c.id]), text: txt(cells[c.id]), ref: ref(cells[c.id]) })), best: cols.map(() => false) };
  });
  // web205: a grid whose words promise a shading ("the darker the cell") or whose meta says so is drawn as a heatmap, its row and column
  // axes named from the meta or the server's own words ("A row a discount rate, a column an exit multiple")
  const how = typeof b.how_to_read === "string" ? b.how_to_read : "";
  const axes = /a row an? ([^,;:]+?),\s*a column an? ([^,;:.]+)/i.exec(how);
  const cells = rows.flatMap((r) => r.cells).filter((c) => c.value != null);
  const isHeat = (m.heat === true || /the darker the cell/i.test(how)) && cells.length >= 2;
  const cellKinds = new Set(list(m.rows).flatMap((r) => (isObj(r.cells) ? Object.values(r.cells) : []).filter((c) => num(c) != null).map((c) => kindOf(c))));
  const lo = cells.length ? cells.reduce((a, c) => ((c.value as number) < (a.value as number) ? c : a)) : null;
  const hi = cells.length ? cells.reduce((a, c) => ((c.value as number) > (a.value as number) ? c : a)) : null;
  const grid = cellKinds.size <= 1;
  const share = rows.map((r) => r.cells.map((c, j) => {
    if (c.value == null) return -1;
    if (grid) return heatShare(c.value, lo!.value as number, hi!.value as number);
    const col = rows.map((x) => x.cells[j].value).filter((v): v is number => v != null);
    const a = Math.min(...col), z = Math.max(...col);
    if (a === z) return -1;          // feat207cmp: every figure of the column the same: no shading (nothing stands apart)
    const t = heatShare(c.value, a, z);
    return cols[j].better === "lower" ? 1 - t : t;
  }));
  const heat = isHeat && lo && hi ? {
    rowAxis: txt(m.row_axis) || (axes ? cap(axes[1].trim()) : ""), colAxis: grid ? txt(m.col_axis) || (axes ? cap(axes[2].trim()) : "") : "",
    lo, hi, mode: grid ? "grid" as const : "columns" as const, share, level: m.scale === "level",
  } : null;
  if (heat) return { cols, rows, heat };
  if (rows.length === 2) cols.forEach((c, i) => {
    const [a, z] = [rows[0].cells[i].value, rows[1].cells[i].value];
    if (a == null || z == null || a === z || !c.better) return;
    const first = c.better === "lower" ? a < z : a > z;
    rows[first ? 0 : 1].best[i] = true;
  });
  return { cols, rows, heat: null };
}

/** web205: a heat cell's share of the grid's range, 0 (the lowest) to 1 (the highest). */
export const heatShare = (v: number | null, lo: number, hi: number) => (v == null ? 0 : hi === lo ? 0.5 : Math.max(0, Math.min(1, (v - lo) / (hi - lo))));

export type Event = { date: string; dateRef?: string; iso: string; name: string; what: string };
export function eventsOf(b: Block): Event[] {
  return list(meta(b).items).map((it) => ({ date: txt(it.date), dateRef: ref(it.date), iso: isObj(it.date) && typeof it.date.value === "string" ? it.date.value : "",
    name: txt(it.name), what: txt(it.kind) }));
}

export type FlowStep = { name: string; text: string; sub: string; extra?: string[]; size?: Pt | null };
/** The parts of a chain or a method, in order: value_chain's stages, nodes' parts, lanes' parts. */
export function stepsOf(b: Block): FlowStep[] {
  const m = meta(b);
  if (b.kind === "value_chain") return list(m.stages).map((s) => ({ name: txt(s.name), text: txt(s.text), sub: txt(s.sub) }));
  if (b.kind === "nodes") return list(m.parts).map((p) => ({ name: txt(p.name), text: txt(p.what), sub: "", extra: list(p.products).map((x) => txt(x.name ?? x)).filter(Boolean) }));
  return list(m.lanes).map((l) => ({ name: txt(l.name), text: txt(l.text), sub: txt(l.sub), extra: (Array.isArray(l.items) ? l.items : []).map((x) => txt(x)).filter(Boolean),
    size: l.revenue ? { label: "Revenue", value: num(l.revenue), text: txt(l.revenue), ref: ref(l.revenue) } : null }));
}

export type Flow = { from: string; to: string; text: string; ref?: string };
export function moneyOf(b: Block): { parties: { title: string; text: string }[]; flows: Flow[] } {
  const m = meta(b);
  const parties = list(m.items).map((i) => ({ title: txt(i.title), text: txt(i.text) }));
  const flows = list(m.flows).map((f) => {
    const a = typeof f.a === "number" ? parties[f.a]?.title ?? "" : "", z = typeof f.b === "number" ? parties[f.b]?.title ?? "" : "";
    const spans = Array.isArray(f.text) ? f.text : [f.text];
    return { from: a, to: z, text: txt(f.text), ref: spans.map((s) => ref(s)).find(Boolean) };
  }).filter((f) => f.from && f.to);
  return { parties, flows };
}

export type CardItem = { title: string; text: unknown; sub: string; badge: string };
export function cardsOf(b: Block): { items: CardItem[]; cols: number } {
  const m = meta(b);
  const items = list(m.items).map((i) => ({ title: txt(i.title), text: i.text ?? i.claim, sub: txt(i.sub), badge: txt(i.badge) || txt(i.tag) }));
  return { items, cols: typeof m.cols === "number" ? m.cols : 2 };
}

export type Tile = { x: number; y: number; w: number; h: number; p: Pt; i: number };
/** A treemap's tiles in a unit square (squarified: rows laid along the shorter side), the largest first. */
export function treemapOf(b: Block, aspect = 2): Tile[] {
  const pts = pointsOf(meta(b).items).map((p, i) => ({ p, i })).filter((t) => (t.p.value ?? 0) > 0).sort((a, z) => (z.p.value ?? 0) - (a.p.value ?? 0));
  const total = pts.reduce((s, t) => s + (t.p.value ?? 0), 0);
  const out: Tile[] = [];
  let x = 0, y = 0, w = 1, h = 1;
  let rest = pts.map((t) => ({ ...t, a: ((t.p.value ?? 0) / total) * aspect }));
  const worst = (row: { a: number }[], side: number) => {
    const s = row.reduce((t, r) => t + r.a, 0), mx = Math.max(...row.map((r) => r.a)), mn = Math.min(...row.map((r) => r.a));
    return Math.max((side * side * mx) / (s * s), (s * s) / (side * side * mn));
  };
  while (rest.length) {
    const side = Math.min(w * aspect, h);
    const row = [rest[0]];
    let i = 1;
    while (i < rest.length && worst([...row, rest[i]], side) <= worst(row, side)) row.push(rest[i++]);
    rest = rest.slice(i);
    const s = row.reduce((t, r) => t + r.a, 0);
    if (w * aspect >= h) {                    // a column on the left, as tall as the space
      const cw = s / h / aspect;
      let yy = y;
      for (const r of row) { const rh = (r.a / s) * h; out.push({ x, y: yy, w: cw, h: rh, p: r.p, i: r.i }); yy += rh; }
      x += cw; w -= cw;
    } else {                                  // a row on top, as wide as the space
      const rh = s / (w * aspect);
      let xx = x;
      for (const r of row) { const cw = (r.a / s) * w; out.push({ x: xx, y, w: cw, h: rh, p: r.p, i: r.i }); xx += cw; }
      y += rh; h -= rh;
    }
  }
  return out;
}

export function matrixOf(b: Block): { cols: { id: string; name: string }[]; rows: { name: string; marks: Record<string, string> }[] } {
  const m = meta(b);
  const cols = list(m.cols).map((c) => ({ id: String(c.id ?? ""), name: txt(c.name) }));
  const rows = list(m.rows).map((r) => {
    const mk = isObj(r.marks) ? r.marks : {};
    return { name: txt(r.name), marks: Object.fromEntries(cols.map((c) => [c.id, mk[c.id] ? (isObj(mk[c.id]) && (mk[c.id] as Record<string, unknown>).basis === "segment" ? "own" : "part") : ""])) };
  });
  return { cols, rows };
}

export type StripRow = { ci?: number; name: string; value: Pt; median: Pt; p10: Pt; p90: Pt; out: boolean; lo: number; hi: number; ticks: number[]; kind: string };
/** A check a row on its own scale: the family's tenth to ninetieth as a band, its median a tick, the company a dot. */
export function stripOf(b: Block): StripRow[] {
  const P = (c: unknown, label: string): Pt => ({ label, value: num(c), text: txt(c), ref: ref(c) });
  return list(meta(b).groups).map((g) => {
    // feat207cmp: a row's own words for its marks where the server names them (a company's own history: "Its own median")
    const w = isObj(meta(b).labels) ? (meta(b).labels as Record<string, unknown>) : {};
    const L = (k: string, d: string) => txt(w[k]) || d;
    const r = { ...(typeof g.ci === "number" ? { ci: g.ci } : {}), name: txt(g.name), value: P(g.value, L("value", "The company")), median: P(g.median, L("median", "Family median")), p10: P(g.p10, L("p10", "Family's tenth")),
      p90: P(g.p90, L("p90", "Family's ninetieth")), out: !!g.out };
    const vs = [r.value, r.median, r.p10, r.p90].map((p) => p.value).filter((v): v is number => v != null);
    const lo = Math.min(...vs), hi = Math.max(...vs);
    // deep206web (web205's leftover: "each row is its own band padded 8%, so every band looks the same length"): a row's scale is a round
    // axis with two or three ticks, reaching zero where zero is near (a share, a rate, a change in days), so the band takes the length its
    // figures give it and a narrow family looks narrow
    const zero = (lo > 0 && lo <= hi * 0.6) || (hi < 0 && hi >= lo * 0.6) || (lo <= 0 && hi >= 0);
    const ax = axisTicks(lo, hi, zero);
    const kind = kindOf(g.value);
    return { ...r, lo: ax.min, hi: ax.max, ticks: ax.ticks, kind };
  }).filter((r) => r.value.value != null);
}

export type PriceLine = { times: string[]; values: (number | null)[]; texts: string[]; name: string; markers: { i: number; name: string; key: string }[];
  /** web205 (the words promise "the grey line is its index", "the shaded band ... and the dashed line is its median"): the index rebased
   *  to the line's first point, by date; the band's ends and median; the line's cell kind (a multiple counts in times, not rupees) */
  kind: string; index: (number | null)[]; indexName: string; band: { lo: Pt; hi: Pt; median: Pt | null } | null;
  /** a month-end line: the points it starts afresh at (monthBreaks), and each point's place by its date (ms), so months left out keep
   *  their width; any other line has neither (its points are evenly spaced) */
  breaks: Set<number>; at: number[] | null };
/** rel247: a line drawn a point a month (the server's `monthly`) stops where months are left out and starts again after them, as the deck's
 *  does: the points more than MONTH_GAP days after the one before. The one rule, on a phone and a computer; the block's note names the
 *  months. The deck's own is app/theme_engine/viz/events.py MONTH_GAP (unit/month-gaps.test.mjs keeps the two the same). */
export const MONTH_GAP = 45;
const dayMs = (times: string[]) => times.map((t) => Date.parse(`${t.slice(0, 10)}T00:00:00Z`));
export function monthBreaks(times: string[]): Set<number> {
  const at = dayMs(times);
  return new Set(at.flatMap((d, i) => (i > 0 && d - at[i - 1] > MONTH_GAP * 86_400_000 ? [i] : [])));
}
export function priceOf(b: Block): PriceLine {
  const m = meta(b);
  const line = list(m.line);
  const times = line.map((p) => String(p.date ?? ""));
  const markers = list(m.markers).map((k) => {
    const d = String(k.date ?? "");
    let i = times.findIndex((t) => t >= d);
    if (i < 0) i = times.length - 1;
    return { i, name: txt(k.name), key: txt(k.key) };
  });
  const idx = new Map(list(m.index).map((p) => [String(p.date ?? ""), num(p.value) ?? num(p.cell)] as const));
  const bd = isObj(m.band) ? m.band : null;
  const end = (x: unknown, label: string): Pt | null => {
    if (!isObj(x)) return null;
    const c = x.cell ?? x.value;
    const v = num(x.value) ?? num(x.cell);
    return v == null ? null : { label, value: v, text: txt(c), ref: ref(c), kind: kindOf(c) };
  };
  const lo = bd ? end(bd.lo, "Tenth percentile") : null, hi = bd ? end(bd.hi, "Ninetieth percentile") : null;
  return { times, values: line.map((p) => num(p.value) ?? num(p.cell)), texts: line.map((p) => txt(p.cell)), name: txt(m.line_name) || "Close", markers,
    kind: line.map((p) => kindOf(p.cell)).find(Boolean) ?? "price", index: times.map((t) => idx.get(t) ?? null), indexName: txt(m.index_name),
    band: lo && hi ? { lo, hi, median: bd ? end(bd.median, "Median") : null } : null, 
    ...(m.monthly === true ? { breaks: monthBreaks(times), at: dayMs(times) } : { breaks: new Set<number>(), at: null }) };
}

// ---------- sizes ----------
/** A chart's plot height for its content and width (px): never a sliver, never a tall block. */
export function heightOf(kind: string, n: number, phone: boolean): number {
  switch (kind) {
    case "columns": return phone ? 200 : 240;
    case "multiple": return phone ? 150 : 160;
    case "line": return phone ? 250 : 260;      // deep206web: a phone draws it 20% shorter again (plotHeight): 200, not a 130 px plot
    case "scatter": return phone ? 260 : 290;
    case "waterfall": return phone ? 230 : 270;
    case "treemap": return phone ? 220 : 260;
    case "dots": return Math.min(320, 34 + n * (phone ? 46 : 40));
    case "strip": return Math.min(360, 20 + n * 40);
    default: return 240;
  }
}

/* deep206web (web205's leftover, owner: "the 6-row table under the heatmap repeats the grid"): a table that only prints what a chart beside
 * it in the same section already draws is folded into that chart, whose own Table switch (or, for a heat grid, the grid itself) carries the
 * same figures; its note moves under the chart. Two forms are recognised, both from the cells' model ids, never from a list of sections:
 *  - every model id the table carries is one the chart carries, and the chart offers the figures as a table (TABLED);
 *  - the table is the heat grid written out a row a cell: each row holds one grid cell (by its id) and, beside it, that cell's row name and
 *    column label, and the table has as many rows as the grid has figures. */
const TABLED = new Set(["time_line", "price_events", "small_multiples", "share_bars", "seasonality", "scatter", "waterfall", "segment_mix",
  "ownership_bars", "treemap", "valuation_dots", "layer_bars", "flag_strip"]);
const rowCells = (r: unknown): unknown[] => (isObj(r) ? (isObj(r.cells) ? Object.values(r.cells) : Object.values(r).filter((v) => v !== r.key)) : []);
function gridLongForm(table: Block, grid: Block): boolean {
  const s = scorecardOf(grid);
  if (!s.heat || s.heat.mode !== "grid") return false;
  const at = new Map<string, Set<string>>();
  s.rows.forEach((r) => r.cells.forEach((c, j) => { if (c.ref && c.value != null) at.set(c.ref, new Set([r.name, s.cols[j].label])); }));
  const rows = table.rows ?? [];
  if (!rows.length || rows.length !== at.size) return false;
  return rows.every((r) => {
    const cs = rowCells(r);
    const hit = cs.find((c) => { const k = ref(c); return k != null && at.has(k); });
    if (!hit) return false;
    const want = at.get(ref(hit)!)!;
    const rest = cs.filter((c) => c !== hit).map((c) => txt(c));
    return rest.length === want.size && rest.every((t) => want.has(t));
  });
}
/** The tables of a section's blocks that fold into a chart of the same section: table index → the chart's index. */
export function foldedTables(blocks: Block[]): Map<number, number> {
  const out = new Map<number, number>();
  blocks.forEach((t, i) => {
    if (t.kind !== "table") return;
    // (a bare "name:" names the rows' labels, not a figure)
    const refs = (t.data_refs ?? []).filter((r) => r && !r.endsWith(":"));
    const j = blocks.findIndex((v, k) => {
      if (k === i || !v.visual) return false;
      const native = nativeKind(v);
      if (!native) return false;
      if (native === "scorecard") return gridLongForm(t, v);
      if (!TABLED.has(native) || !refs.length) return false;
      const have = new Set(v.data_refs ?? []);
      return refs.every((r) => have.has(r));
    });
    if (j >= 0) out.set(i, j);
  });
  return out;
}
