/* R211 (the owner, 24 Dec: "more editable options?" of the two sliders under "What the price assumes"): the grid's own arithmetic
 * (company_engine/model/valuation.implied_growth) with every input open to the reader: today's multiple, the exit multiple, the discount
 * rate, the years, and dividends put back in. At the page's own inputs it gives the grid's own cell (unit/r211-assumes.test.mjs). No price,
 * fair value or forecast comes out of it: only the growth a year that today's price needs. */
import { cellText, type DocSpecWeb } from "../components/theme/docspec";

export type Inputs = { start: number; exit: number; rate: number; years: number; dividend: number };
export type Assumes = { base: Inputs; metric: "P/E" | "P/B" | "multiple"; grows: string; delivered: { label: string; text: string }[] };
export type Bound = { min: number; max: number; step: number };

/** The growth a year (%) with start x (1 + rate)^years = exit x (1 + growth)^years x (1 + dividend)^years; null when an input is not above nil. */
export function neededGrowth({ start, exit, rate, years, dividend }: Inputs): number | null {
  if (!(start > 0) || !(exit > 0) || !(years > 0) || !(rate > -100) || !(dividend >= 0)) return null;
  const g = (((start / exit) ** (1 / years)) * (1 + rate / 100)) / (1 + dividend / 100) - 1;
  return Number.isFinite(g) ? g * 100 : null;
}

type Cell = { text?: string; value?: number | null } | null | undefined;
const num = (c: unknown): number | null => {
  const v = (c as Cell)?.value;
  if (typeof v === "number" && Number.isFinite(v)) return v;
  const t = parseFloat(cellText(c).replace("−", "-").replace(/[+,%x]/g, ""));
  return Number.isFinite(t) ? t : null;
};

const YEARS = 10;                 // the grid's own years

/** The tool's starting inputs, read from the grid the server sent (its middle rate and middle exit multiple): today's multiple as the server
 *  says it, else worked back from the grid's cells. null when the page has no grid. */
export function assumesOf(spec: DocSpecWeb | null | undefined): Assumes | null {
  const sec = spec?.sections?.find((s) => s.kind === "assumes" || s.id === "assumes");
  const meta = (sec?.blocks?.find((b) => b.id === "assumes_grid")?.meta ?? {}) as {
    rows?: { name?: unknown; cells?: Record<string, unknown> }[]; cols?: { id: string; label?: unknown }[]; start?: unknown; metric?: string };
  const rows = Array.isArray(meta.rows) ? meta.rows : [], cols = Array.isArray(meta.cols) ? meta.cols : [];
  if (!rows.length || !cols.length) return null;
  const rate = num(rows[Math.floor(rows.length / 2)].name), exit = num(cols[Math.floor(cols.length / 2)].label);
  let start = typeof meta.start === "number" ? meta.start : null;
  if (start == null) {
    const back: number[] = [];
    for (const r of rows) for (const c of cols) {
      const g = num(r.cells?.[c.id]), rr = num(r.name), x = num(c.label);
      if (r.cells?.[c.id] != null && g != null && rr != null && x != null) back.push(x * ((1 + g / 100) / (1 + rr / 100)) ** YEARS);
    }
    back.sort((a, b) => a - b);
    start = back.length ? back[Math.floor(back.length / 2)] : null;
  }
  if (rate == null || exit == null || start == null || start <= 0 || exit <= 0) return null;
  const tiles = (sec?.blocks?.find((b) => b.id === "assumes_history")?.meta as { tiles?: { label?: string; value?: unknown }[] } | undefined)?.tiles ?? [];
  const delivered = tiles.filter((t) => t.label && !/^Today/.test(t.label)).map((t) => ({ label: String(t.label), text: cellText(t.value) })).filter((t) => t.text && t.text !== "–");
  const metric = meta.metric === "pb" ? "P/B" : meta.metric === "pe" ? "P/E" : "multiple";
  return { base: { start, exit, rate, years: YEARS, dividend: 0 }, metric, delivered,
    grows: metric === "P/B" ? "book value" : metric === "P/E" ? "profit" : "profit or book value" };
}

const tidy = (v: number, step: number) => Math.round(v / step) * step;
/** Each input's range: wide enough to try a different view, never nil. */
export function bounds(b: Inputs): Record<keyof Inputs, Bound> {
  const mult = (v: number): Bound => { const step = v < 20 ? 0.1 : v < 100 ? 0.5 : 1; return { min: Math.max(step, tidy(v * 0.25, step)), max: tidy(v * 3, step), step }; };
  return { start: mult(b.start), exit: mult(b.exit), rate: { min: 4, max: 25, step: 0.5 }, years: { min: 3, max: 25, step: 1 }, dividend: { min: 0, max: 8, step: 0.1 } };
}

export const growthText = (g: number | null) => (g == null ? null : `${g < 0 ? "−" : "+"}${Math.abs(g).toFixed(1)}%`);
