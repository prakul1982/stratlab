/* Market movers, kept apart from the page so it can be tested on its own (unit/movers.test.mjs): what the server sends, each list's name
 * and the figure it is sorted by, and a row's figures in words. Facts only: a list is sorted by a figure, nothing more. */

/** One stock in a list: `cap` its market value in the market's unit (₹ crore, $ million); `chg` the day's change in percent; `vol` the
 * day's volume and `avg` its average over the 20 sessions before; `vx` the one over the other; `tv` the value traded (close × volume, in
 * rupees or dollars); `hi` and `lo` the 52-week high and low. */
export type MoverRow = { s: string; n: string; cap: number | null; px: number | null; chg: number | null; vol: number | null; avg: number | null;
  vx: number | null; tv: number | null; hi: number | null; lo: number | null };

export const LISTS = ["gainers", "losers", "traded", "spikes", "highs", "lows"] as const;
export type ListId = (typeof LISTS)[number];

export type MoversView = {
  market: "IN" | "US"; universe: string; universe_name: string; universes: { id: string; name: string }[]; as_of: string | null;
  cap_unit: string; pending: boolean; marks: boolean; min_cap: number | null; top: number; members: number; with_prices: number; matching: number;
  lists: Record<ListId, { total: number; rows: MoverRow[] }>;
  /** Free: the top rows of the default index only; `plan` names the plan with the rest */
  locked: boolean; plan?: string;
  /** LIVE13A-012/-029: the live round's prices of a later day than `as_of`, and whether the latest session's closes are still being added */
  live?: import("./heatmap").LiveOf | null; behind?: boolean; unsettled?: boolean;
  /** Release 241: every company of the group for the picture, as column names and rows; absent from an older server. Free has no 52-week columns */
  every?: { cols: string[]; rows: (string | number | null)[][] };
};

/* ---------- Release 241: every company of the group, for the picture and the whole lists ---------- */
/** `sec` its sector; `r` its change over PERIODS (lib/heatmap), in order; `nh` / `nl` a new 52-week high or low that day. */
export type EveryRow = MoverRow & { sec: string | null; r: (number | null)[]; nh: boolean; nl: boolean };
const R_COLS = ["r1d", "r1w", "r1m", "r3m", "rytd", "r1y"];

export function everyOf(v: Pick<MoversView, "every"> | null): EveryRow[] | null {
  if (!v?.every) return null;
  const at = Object.fromEntries(v.every.cols.map((c, i) => [c, i])) as Record<string, number>;
  const num = (r: (string | number | null)[], k: string) => { const x = at[k] === undefined ? null : r[at[k]]; return typeof x === "number" ? x : null; };
  return v.every.rows.map((r) => {
    const vol = num(r, "vol"), avg = num(r, "avg"), ch = R_COLS.map((k) => num(r, k));
    return { s: String(r[at.s]), n: String(r[at.n] ?? r[at.s]), sec: (r[at.sec] as string | null) ?? null, cap: num(r, "cap"), px: num(r, "px"), chg: ch[0], r: ch, vol, avg,
      vx: vol != null && avg ? Math.round(vol / avg * 100) / 100 : null, tv: num(r, "tv"), hi: num(r, "hi"), lo: num(r, "lo"), nh: num(r, "nh") === 1, nl: num(r, "nl") === 1 };
  });
}

/** How far the price is under its 52-week high (0 or below), and over its low, in percent. */
export const offHigh = (r: MoverRow): number | null => (r.px != null && r.hi ? Math.min(0, (r.px / Math.max(r.hi, r.px) - 1) * 100) : null);
export const offLow = (r: MoverRow): number | null => (r.px != null && r.lo ? Math.max(0, (r.px / Math.min(r.lo, r.px) - 1) * 100) : null);

/** What each of the page's filters may stand at; "" is no filter. `mv`: the move over the period; `vol`: the day's volume against its average;
 * `wk`: where the price is in its 52 weeks. */
export const MOVES = [{ value: "", label: "Any" }, { value: "up", label: "Rose" }, { value: "down", label: "Fell" }, { value: "2", label: "2% or more, either way" }, { value: "5", label: "5% or more, either way" }, { value: "10", label: "10% or more, either way" }];
export const VOLUMES = [{ value: "", label: "Any" }, { value: "1", label: "Above its average" }, { value: "2", label: "2× or more" }, { value: "5", label: "5× or more" }, { value: "10", label: "10× or more" }, { value: "under", label: "Under its average" }];
export const WEEKS = [{ value: "", label: "Any" }, { value: "nh", label: "New high" }, { value: "nl", label: "New low" }, { value: "h5", label: "Within 5% of its high" }, { value: "h10", label: "Within 10% of its high" }, { value: "l5", label: "Within 5% of its low" }, { value: "l10", label: "Within 10% of its low" }];

export interface MoverFilter { sectors: string[]; min: number; mv: string; vol: string; wk: string; q: string; /** the period, as a place in `r` */ p: number }
export function filterMovers(rows: EveryRow[], f: MoverFilter): EveryRow[] {
  const q = f.q.trim().toLowerCase(), secs = new Set(f.sectors), far = Number(f.mv);
  return rows.filter((r) => {
    const c = r.r[f.p];
    if (secs.size && !secs.has(r.sec ?? "Other")) return false;
    if (f.min && !((r.cap ?? 0) >= f.min)) return false;
    if (q && !r.s.toLowerCase().startsWith(q) && !r.n.toLowerCase().includes(q)) return false;
    if (f.mv === "up" ? !((c ?? 0) > 0) : f.mv === "down" ? !((c ?? 0) < 0) : far ? !(Math.abs(c ?? 0) >= far) : false) return false;
    if (f.vol === "under" ? !(r.vx != null && r.vx < 1) : f.vol ? !(r.vx != null && (f.vol === "1" ? r.vx > 1 : r.vx >= Number(f.vol))) : false) return false;
    if (f.wk === "nh") return r.nh;
    if (f.wk === "nl") return r.nl;
    if (f.wk) { const d = f.wk[0] === "h" ? offHigh(r) : offLow(r); return d != null && Math.abs(d) <= Number(f.wk.slice(1)); }
    return true;
  });
}

/** A list, whole, by the server's own rules (backend movers.lists_of), over the period at `p`. */
export function listOf(rows: EveryRow[], list: ListId, p = 0): EveryRow[] {
  const by = (of: EveryRow[], key: (r: EveryRow) => number | null, desc: boolean) =>
    of.filter((r) => key(r) != null).sort((a, b) => (desc ? key(b)! - key(a)! : key(a)! - key(b)!) || (b.cap ?? 0) - (a.cap ?? 0) || (a.s < b.s ? -1 : 1));
  const c = (r: EveryRow) => r.r[p] ?? null;
  if (list === "gainers") return by(rows.filter((r) => (c(r) ?? 0) > 0), c, true);
  if (list === "losers") return by(rows.filter((r) => (c(r) ?? 0) < 0), c, false);
  if (list === "traded") return by(rows.filter((r) => r.tv), (r) => r.tv, true);
  if (list === "spikes") return by(rows.filter((r) => (r.vol ?? 0) > 0 && (r.vx ?? 0) > 1), (r) => r.vx, true);
  return by(rows.filter((r) => (list === "highs" ? r.nh : r.nl)), (r) => c(r) ?? 0, list === "highs");
}
/** A name as a sentence says it: no "Ltd" at its end. */
export const shortName = (n: string): string => n.replace(/[ ,]+(Ltd|Limited|Inc|Incorporated|Corp|Corporation|plc|Co)\.?$/i, "");

export type { DayOf, LiveOf } from "./heatmap";

/** Each list's tab name, what it is sorted by (one line under the table), and its own figure's column. */
export const LIST_META: Record<ListId, { label: string; what: string; figure: string }> = {
  gainers: { label: "Gainers", what: "The largest rises at the close, from the close before.", figure: "Volume vs average" },
  losers: { label: "Losers", what: "The largest falls at the close, from the close before.", figure: "Volume vs average" },
  traded: { label: "Most traded", what: "The most value traded: the closing price times the day's volume.", figure: "Value traded" },
  spikes: { label: "Volume spikes", what: "The day's volume as a multiple of its average over the 20 sessions before, among stocks above their average.", figure: "Volume vs average" },
  highs: { label: "52-week highs", what: "Stocks whose day's high was above every high of the 52 weeks before.", figure: "52-week high" },
  lows: { label: "52-week lows", what: "Stocks whose day's low was below every low of the 52 weeks before.", figure: "52-week low" },
};

export const isList = (v: string | null): v is ListId => !!v && (LISTS as readonly string[]).includes(v);

/** "4.1×" of the average volume, or "–". */
export const times = (v: number | null): string => (v == null ? "–" : `${v.toFixed(1)}×`);

/** The figure a list adds to every row, as a number for the CSV: the multiple, the value traded, or the 52-week high or low. */
export function figureOf(list: ListId, r: MoverRow): number | null {
  return list === "traded" ? r.tv : list === "highs" ? r.hi : list === "lows" ? r.lo : r.vx;
}

/** "The top 5 of 312" when a list is cut (Free's teaser, or a long list), else "All 12"; "" for none. */
export function countLine(shown: number, total: number): string {
  if (!total) return "";
  return shown < total ? `The top ${shown} of ${total.toLocaleString("en-IN")}` : `All ${total.toLocaleString("en-IN")}`;
}
