/* What a theme's first card is drawn from (Release 241): the companies the theme's figures count, and nothing else. */
import type { Dive, DiveRow, PriceRow, Prices } from "./theme";
import { PARTS } from "../components/kit/blocks/colours";
import type { Tint } from "../components/kit/blocks/icons";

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
export const PERIODS = ["1M", "3M", "6M", "1Y", "3Y"] as const;
export const PERIOD_NAME = { "1M": "1 month", "3M": "3 months", "6M": "6 months", "1Y": "1 year", "3Y": "3 years" } as const;
/** The periods the server has worked out: a read kept before the six months were added has none, and no empty row for them. */
export const heldPeriods = (p: Prices | null) => PERIODS.filter((k) => k !== "6M" || !!p?.median[k] || p?.returns?.[k]?.bench != null);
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
export type Place = "1M" | "3M" | "6M" | "1Y" | "3Y" | "margin" | "net" | "growth" | "pe" | "debt" | "roce" | "high";
export const PLACES: { value: Place; label: string; group: string }[] = [
  { value: "1M", label: "Return, 1 month", group: "Share price" }, { value: "3M", label: "Return, 3 months", group: "Share price" }, { value: "6M", label: "Return, 6 months", group: "Share price" }, { value: "1Y", label: "Return, 1 year", group: "Share price" },
  { value: "3Y", label: "Return, 3 years", group: "Share price" }, { value: "high", label: "Under its 1-year high", group: "Share price" },
  { value: "growth", label: "Revenue growth", group: "Business" }, { value: "margin", label: "EBITDA margin", group: "Business" }, { value: "net", label: "Net margin", group: "Business" }, { value: "roce", label: "ROCE", group: "Business" },
  { value: "debt", label: "Debt to equity", group: "Business" }, { value: "pe", label: "P/E", group: "Value" },
];
export const SIZES = [{ value: "cap", label: "Market value" }, { value: "revenue", label: "Revenue" }, { value: "same", label: "All the same" }];
export const COLOURS = [{ value: "place", label: "Side of the line" }, { value: "part", label: "Part" }, { value: "above200", label: "200-day average" }, { value: "growth", label: "Revenue growth" }, { value: "profit", label: "Profit or loss" }];
export const isReturn = (p: string): p is (typeof PERIODS)[number] => (PERIODS as readonly string[]).includes(p);

/** Where a company sits for one choice; null when the figure isn't there. */
export function placeOf(c: DiveRow, r: PriceRow | undefined, by: Place): number | null {
  if (isReturn(by)) return r?.ret[by] ?? null;
  return by === "margin" ? (c.nm?.includes("ebitda") ? null : c.ebitda) : by === "net" ? (c.nm?.includes("net") ? null : c.net) : by === "growth" ? c.sales_1y : by === "pe" ? c.pe : by === "debt" ? c.debt_equity : by === "roce" ? c.roce : c.from_high;
}
export const middle = (xs: (number | null)[]): number | null => mid(xs.filter((x): x is number => x != null));

export interface Dot { id: string; name: string; size: number; value: number; tone: "up" | "down" | "flat"; /** the colour of its part, when the circles are coloured by it */ tint?: Tint; part: string }
/** The circles for a set of choices, with how many companies have no figure to place them by. */
export function dots(dive: Dive, prices: Prices | null, o: { by: Place; size: string; colour: string; part: string }, line: number | null): { items: Dot[]; missing: number; of: number } {
  const px = new Map((prices?.companies ?? []).map((r) => [r.symbol, r]));
  const all = members(dive).filter((c) => o.part === "all" || c.part === o.part);
  const items: Dot[] = [], tints = partTints(dive);
  for (const c of all) {
    const r = px.get(c.symbol), value = placeOf(c, r, o.by), size = o.size === "same" ? 1 : o.size === "revenue" ? c.revenue : c.cap;
    if (value == null || !size || size <= 0) continue;
    const t = o.colour === "part" ? null : o.colour === "above200" ? r?.above200 : o.colour === "growth" ? (c.sales_1y == null ? null : c.sales_1y > 0) : o.colour === "profit" ? (c.profit == null ? null : c.profit > 0) : line == null ? null : value > line;
    items.push({ id: c.symbol, name: c.name, size, value, tone: t == null ? "flat" : t ? "up" : "down", part: c.part, ...(o.colour === "part" ? { tint: tints.get(c.part) } : {}) });
  }
  return { items, missing: all.length - items.length, of: all.length };
}

/** One colour for a part wherever the page draws it: the band, its box, the circles and the table. */
export const partTints = (dive: Pick<Dive, "layers">): Map<string, Tint> => new Map(dive.layers.map((l, i) => [l.layer, PARTS[i % PARTS.length]]));

export interface PartShare { id: string; name: string; tint: Tint; /** the companies the theme counts in it */ count: number; /** all it lists */ listed: number; value: number }
/** What the theme is made of: each part's companies and their market value together, beside the theme's. */
export function partShares(dive: Dive): PartShare[] {
  const tints = partTints(dive), own = dive.layers.map((l) => ({ l, cs: l.companies.filter(counted) }));
  return own.map(({ l, cs }) => ({ id: l.layer, name: l.layer, tint: tints.get(l.layer)!, count: cs.length, listed: l.listed ?? l.companies.length, value: cs.reduce((s, c) => s + (c.cap ?? 0), 0) }));
}
/** The two ends of the picture: the companies furthest along for the figure that places them, each once, for four companies or more. */
export function ends(items: readonly Dot[]): [Dot, Dot] | null {
  if (items.length < 4) return null;
  const s = [...items].sort((a, b) => b.value - a.value || a.name.localeCompare(b.name));
  return [s[0], s[s.length - 1]];
}
