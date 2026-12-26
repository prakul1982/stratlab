/* What a theme's first card is drawn from (Release 241): the companies the theme's figures count, and nothing else. */
import type { Dive, DiveRow, Layer, PriceRow, Prices } from "./theme";
import type { Part } from "./viz";

export const counted = (c: DiveRow): boolean => c.calc?.in !== false;
export type Member = DiveRow & { part: string };

/** Every company in the theme's totals once, with the part it is in. */
export function members(dive: Dive): Member[] {
  const seen = new Set<string>(), out: Member[] = [];
  for (const l of dive.layers) for (const c of l.companies) if (counted(c) && !seen.has(c.symbol)) { seen.add(c.symbol); out.push({ ...c, part: l.layer }); }
  return out;
}

const mid = (xs: number[]): number | null => {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const PERIODS = ["1M", "3M", "1Y", "3Y"] as const;
const one = (v: number) => Math.round(v * 10) / 10;

/** The day's prices with every summary worked out over the companies the theme counts, so a company listed for its link to the theme but left out of its
 * totals (a conglomerate) is out of its middle return as well. The company rows stay whole. The page's price tables and its first card read this one. */
export function countedPrices(p: Prices | null, dive: Dive | null): Prices | null {
  if (!p || !dive) return p;
  const set = new Set(members(dive).map((c) => c.symbol));
  const rows = p.companies.filter((c) => set.has(c.symbol));
  if (!rows.length || rows.length === p.companies.length) return p;
  const share = (k: "above200" | "near_high" | "near_low") => {
    const v = rows.map((r) => r[k]).filter((x): x is boolean => x != null), count = v.filter(Boolean).length;
    return { n: v.length, count, share: v.length ? Math.round((count / v.length) * 100) : null };
  };
  const over = (k: (typeof PERIODS)[number]) => rows.map((r) => r.ret[k]).filter((x): x is number => x != null);
  return {
    ...p, above200: share("above200"), near_high: share("near_high"), near_low: share("near_low"),
    median: Object.fromEntries(PERIODS.map((k) => { const v = over(k); return [k, v.length ? { median: one(mid(v)!), n: v.length } : null]; })),
    returns: p.returns && Object.fromEntries(PERIODS.map((k) => { const v = over(k); return [k, { theme: v.length ? one(v.reduce((a, b) => a + b, 0) / v.length) : null, bench: p.returns?.[k]?.bench ?? null }]; })),
  };
}

/* ---------- the choices ---------- */
export type Place = "1M" | "3M" | "1Y" | "3Y" | "margin" | "growth" | "pe" | "debt" | "roce" | "high";
export const PLACES: { value: Place; label: string; group: string }[] = [
  { value: "1M", label: "Return, 1 month", group: "Share price" }, { value: "3M", label: "Return, 3 months", group: "Share price" }, { value: "1Y", label: "Return, 1 year", group: "Share price" },
  { value: "3Y", label: "Return, 3 years", group: "Share price" }, { value: "high", label: "Under its 1-year high", group: "Share price" },
  { value: "growth", label: "Revenue growth", group: "Business" }, { value: "margin", label: "EBITDA margin", group: "Business" }, { value: "roce", label: "ROCE", group: "Business" },
  { value: "debt", label: "Debt to equity", group: "Business" }, { value: "pe", label: "P/E", group: "Value" },
];
export const SIZES = [{ value: "cap", label: "Market value" }, { value: "revenue", label: "Revenue" }, { value: "same", label: "All the same" }];
export const COLOURS = [{ value: "place", label: "Side of the line" }, { value: "above200", label: "200-day average" }, { value: "growth", label: "Revenue growth" }, { value: "profit", label: "Profit or loss" }];
export const isReturn = (p: string): p is "1M" | "3M" | "1Y" | "3Y" => p === "1M" || p === "3M" || p === "1Y" || p === "3Y";

/** Where a company sits for one choice; null when the figure isn't there. */
export function placeOf(c: DiveRow, r: PriceRow | undefined, by: Place): number | null {
  if (isReturn(by)) return r?.ret[by] ?? null;
  return by === "margin" ? (c.nm?.includes("ebitda") ? null : c.ebitda) : by === "growth" ? c.sales_1y : by === "pe" ? c.pe : by === "debt" ? c.debt_equity : by === "roce" ? c.roce : c.from_high;
}
export const middle = (xs: (number | null)[]): number | null => mid(xs.filter((x): x is number => x != null));

export interface Dot { id: string; name: string; size: number; value: number; tone: "up" | "down" | "flat"; part: string }
/** The circles for a set of choices, with how many companies have no figure to place them by. */
export function dots(dive: Dive, prices: Prices | null, o: { by: Place; size: string; colour: string; part: string }, line: number | null): { items: Dot[]; missing: number; of: number } {
  const px = new Map((prices?.companies ?? []).map((r) => [r.symbol, r]));
  const all = members(dive).filter((c) => o.part === "all" || c.part === o.part);
  const items: Dot[] = [];
  for (const c of all) {
    const r = px.get(c.symbol), value = placeOf(c, r, o.by), size = o.size === "same" ? 1 : o.size === "revenue" ? c.revenue : c.cap;
    if (value == null || !size || size <= 0) continue;
    const t = o.colour === "above200" ? r?.above200 : o.colour === "growth" ? (c.sales_1y == null ? null : c.sales_1y > 0) : o.colour === "profit" ? (c.profit == null ? null : c.profit > 0) : line == null ? null : value > line;
    items.push({ id: c.symbol, name: c.name, size, value, tone: t == null ? "flat" : t ? "up" : "down", part: c.part });
  }
  return { items, missing: all.length - items.length, of: all.length };
}

/** What the theme is made of: each part's companies' market value together, its largest company named. */
export function parts(dive: Dive, name: (c: DiveRow) => string): Part[] {
  return dive.layers.map((l: Layer) => {
    const cs = l.companies.filter((c) => counted(c) && (c.cap ?? 0) > 0).sort((a, b) => b.cap! - a.cap!);
    return { id: l.layer, name: l.layer, value: cs.reduce((s, c) => s + c.cap!, 0), lead: cs[0] ? name(cs[0]) : null, count: cs.length };
  }).filter((p) => p.value > 0);
}
